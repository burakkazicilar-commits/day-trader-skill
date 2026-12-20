"""Regression tests for the final review's Important findings."""
import datetime as dt
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

from _load import ROOT  # noqa: F401

from viop_bot.bars import IST
from viop_bot.config import load_config
from viop_bot.engine import Engine
from viop_bot.fake_feed import FakeFeed
from viop_bot.feeds import YahooFeed
from viop_bot.news import fetch_headlines
from viop_bot.paper import PaperLedger
from viop_bot import state as state_mod
from viop_bot.state import State

SPEC = {"multiplier": 10.0, "tick": 0.25, "source": "fake"}
NOW = dt.datetime(2026, 12, 21, 9, 0, tzinfo=IST)


def engine(feed, d=None):
    cfg = load_config(None)
    d = d or tempfile.mkdtemp()
    st = State(d)
    led = PaperLedger(os.path.join(d, "ledger.json"), cfg["paper"])
    def off(*a, **k):
        raise OSError("offline")
    return Engine(cfg, feed, st, led, analyst_client=types.SimpleNamespace(), fetch=off, rss_fetch=off), led, st


class Fixes(unittest.TestCase):
    # 1a
    def test_naive_rss_date_does_not_crash(self):
        xml = ('<rss><channel><item><title>A</title><pubDate>Mon, 21 Dec 2026 08:10:00</pubDate></item>'
               '<item><title>B</title><pubDate>Mon, 21 Dec 2026 08:20:00 -0000</pubDate></item></channel></rss>')
        items = fetch_headlines(["u"], NOW, lambda u: xml)
        # no zone and "-0000" (RFC 2822: zone unknown) are both read as Istanbul time: 08:10 and 08:20, before 09:00
        self.assertEqual(sorted(i["title"] for i in items), ["A", "B"])

    # 1b
    def test_safe_tick_survives_feed_errors(self):
        class Bad(FakeFeed):
            def last_price(self, key):
                raise OSError("HTTP 429")
        eng, led, st = engine(Bad({}, {}))
        t = NOW.replace(hour=11)
        led.open("XU030", 1, 1, 13900.0, 13800.0, 14100.0, SPEC, t.replace(hour=10, minute=31), "x")
        eng.safe_tick(t)
        self.assertTrue(any(e.get("type") == "error" for e in st.journal_tail(20)))

    # 1c
    def test_state_write_retries_permission_error(self):
        st = State(tempfile.mkdtemp())
        real, calls = os.replace, []
        def flaky(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError("WinError 32")
            return real(a, b)
        with mock.patch.object(state_mod.os, "replace", flaky), mock.patch.object(state_mod.time, "sleep", lambda s: None):
            st.write("x", {"a": 1})
        self.assertEqual(st.read("x", None), {"a": 1})

    # 2
    def test_yesterdays_position_is_flattened_at_once(self):
        eng, led, _ = engine(FakeFeed({}, {}, ticks={"XU030": 13950.0}))
        led.open("XU030", 1, 1, 13900.0, 13800.0, 14100.0, SPEC, dt.datetime(2026, 12, 18, 15, 0, tzinfo=IST), "x")
        eng.tick(NOW.replace(hour=9, minute=35))
        self.assertEqual(led.open_positions(), [])
        self.assertEqual(led.positions[0]["close_reason"], "önceki günden kalan")

    def test_launcher_has_no_pause(self):
        with open(os.path.join(ROOT, "viop_bot", "baslat.bat"), encoding="utf-8") as fh:
            self.assertNotIn("pause", fh.read().lower())

    # 3
    def test_live_stop_gap_fills_at_price(self):
        eng, led, _ = engine(FakeFeed({}, {}, ticks={"XU030": 13700.0}))
        t = NOW.replace(hour=14, minute=5)
        led.open("XU030", 1, 1, 13900.0, 13800.0, 14100.0, SPEC, t.replace(hour=13, minute=40), "x")
        eng.manage(t)
        self.assertEqual(led.positions[0]["exit"], 13700.0 - 0.25)

    # 4
    def test_yahoo_bar_closed_only_after_delay(self):
        f = YahooFeed(load_config(None), fetch=None)
        bar = dict(t=dt.datetime(2026, 12, 21, 12, 30, tzinfo=IST), o=1, h=1, l=1, c=1)
        f._h1 = lambda key: [bar]
        self.assertEqual(f.closed_bars("XU030", "H1", 5, dt.datetime(2026, 12, 21, 13, 35, tzinfo=IST)), [])
        self.assertEqual(len(f.closed_bars("XU030", "H1", 5, dt.datetime(2026, 12, 21, 13, 46, tzinfo=IST))), 1)


def fake_mt5(days_of_rates, symbols):
    m = types.ModuleType("MetaTrader5")
    m.TIMEFRAME_H1, m.ACCOUNT_TRADE_MODE_DEMO = 16385, 0
    m.initialize = lambda **kw: True
    m.last_error = lambda: (0, "")
    m.symbols_get = lambda group=None: [types.SimpleNamespace(name=s) for s in symbols]
    m.symbol_select = lambda s, on: True
    m.copy_rates_from_pos = lambda sym, tf, start, n: days_of_rates
    m.symbol_info = lambda s: types.SimpleNamespace(trade_contract_size=10.0, trade_tick_size=0.25)
    m.symbol_info_tick = lambda s: types.SimpleNamespace(last=1.0, bid=1.0)
    m.account_info = lambda: types.SimpleNamespace(trade_mode=0)
    return m


class MT5Fixes(unittest.TestCase):
    def rates(self, offset_h):
        # server times for 2026-12-21 09:00 .. 20:00 Istanbul, written as server-clock epoch seconds
        base = dt.datetime(2026, 12, 21, tzinfo=dt.timezone.utc)
        out = []
        for h in range(9, 21):
            ts = int((base + dt.timedelta(hours=h - 3 + offset_h)).timestamp())
            out.append({"time": ts, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0})
        return out

    # 5 + 6
    def test_offset_from_config_and_session_filter(self):
        cfg = load_config(None)
        cfg["mt5"]["server_utc_offset_hours"] = 2
        with mock.patch.dict(sys.modules, {"MetaTrader5": fake_mt5(self.rates(2), ["F_XU0300227"])}):
            from viop_bot.feeds import MT5Feed
            f = MT5Feed(cfg)
            bars = f.closed_bars("XU030", "H1", 50, dt.datetime(2026, 12, 21, 23, 59, tzinfo=IST))
        self.assertEqual([b["t"].hour for b in bars], list(range(10, 18)))

    # 7
    def test_symbol_re_resolved_when_day_changes(self):
        cfg = load_config(None)
        with mock.patch.dict(sys.modules, {"MetaTrader5": fake_mt5([], ["F_XU0301226", "F_XU0300227"])}):
            from viop_bot.feeds import MT5Feed
            f = MT5Feed(cfg)
            self.assertEqual(f.resolve_symbol("XU030", dt.date(2026, 12, 28)), "F_XU0301226")
            self.assertEqual(f.symbol_for("XU030", dt.date(2026, 12, 29)), "F_XU0300227")


if __name__ == "__main__":
    unittest.main()
