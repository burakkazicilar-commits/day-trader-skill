import datetime as dt
import gzip
import json
import os
import tempfile
import types
import unittest

from _load import FIX

from viop_bot.backtest import backtest
from viop_bot.bars import IST, load_yahoo_chart
from viop_bot.config import load_config
from viop_bot.engine import Engine
from viop_bot.fake_feed import FakeFeed
from viop_bot.paper import PaperLedger
from viop_bot.state import State

BARS = load_yahoo_chart(json.load(gzip.open(os.path.join(FIX, "viop", "xu030_1h.json.gz"), "rt", encoding="utf-8")))
SPEC = {"multiplier": 10.0, "tick": 0.25}


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def analyst_client(direction, conf=80):
    def create(**kw):
        one = {"direction": direction, "confidence": conf, "reasons": ["test"], "risk_times": []}
        neutral = {"direction": "neutral", "confidence": 0, "reasons": [], "risk_times": []}
        payload = {"summary": "test", "XU030": one, "GOLD": dict(one), "USD": neutral}
        return types.SimpleNamespace(stop_reason="end_turn", model=kw["model"],
                                     content=[types.SimpleNamespace(type="text", text=json.dumps(payload))])
    return types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))


def no_net(*a, **k):
    raise OSError("offline")


class EngineTests(unittest.TestCase):
    def make(self, feed_bars=None, direction="up", cfg=None, state_dir=None, posts=None):
        cfg = cfg or load_config(None)
        cfg["higher_timeframes"] = []
        cfg["bias"]["require_daily_trend_agreement"] = False
        cfg["telegram"]["enabled"] = True
        self.dir = state_dir or tempfile.mkdtemp()
        self.clock = Clock(None)
        bars = BARS if feed_bars is None else feed_bars
        feed = FakeFeed({"XU030": bars, "GOLD": bars}, {"XU030": SPEC, "GOLD": SPEC}, now_fn=self.clock)
        state = State(self.dir)
        ledger = PaperLedger(os.path.join(self.dir, "ledger.json"), cfg["paper"])
        self.posts = posts if posts is not None else []
        eng = Engine(cfg, feed, state, ledger, analyst_client=analyst_client(direction), fetch=no_net,
                     rss_fetch=no_net, post=lambda url, data: self.posts.append(data["text"]) or True,
                     env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"})
        return eng, ledger, state

    def run_day(self, eng, day, start=(8, 55), end=(18, 45), step=15):
        t = dt.datetime(day.year, day.month, day.day, start[0], start[1], tzinfo=IST)
        stop = t.replace(hour=end[0], minute=end[1])
        while t <= stop:
            self.clock.t = t
            eng.tick(t)
            t += dt.timedelta(minutes=step)

    def signal_day(self):
        cfg = load_config(None)
        tr = [x for x in backtest(BARS, cfg, "tested")["trades"] if x["side"] > 0 and x["t"].hour <= 15]
        return tr[-1]["t"].date()

    def test_full_day_paper_trade(self):
        day = self.signal_day()
        eng, ledger, state = self.make()
        self.run_day(eng, day)
        card = ledger.day_card(day)
        self.assertEqual(card["trades"], 1)
        self.assertEqual(ledger.open_positions(), [])
        self.assertTrue(any("Gün sonu" in p for p in self.posts), self.posts)
        self.assertTrue(any("SABAH RAPORU" in p for p in self.posts))
        snap = state.office_snapshot()
        self.assertEqual(snap["day_card"]["trades"], 1)

    def test_test_summary_after_a_day(self):
        day = self.signal_day()
        eng, ledger, state = self.make()
        self.run_day(eng, day)
        ts = state.office_snapshot()["test"]
        self.assertEqual((ts["days"], ts["trades"], ts["target_days"]), (1, 1, 10))
        self.assertIn("net_tl", ts)
        self.assertTrue(any("Test günü 1/10" in p for p in self.posts), self.posts[-1])

    def test_engine_survives_empty_feed(self):
        eng, ledger, _ = self.make(feed_bars=[])
        self.run_day(eng, dt.date(2026, 12, 21))
        self.assertEqual(ledger.positions, [])

    def test_never_against_morning_direction(self):
        day = self.signal_day()
        eng, ledger, _ = self.make(direction="down")
        self.run_day(eng, day)
        self.assertTrue(all(p["side"] < 0 for p in ledger.positions))

    def test_restart_resumes_open_position(self):
        day = self.signal_day()
        eng, ledger, state = self.make()
        self.run_day(eng, day, end=(17, 0))
        opened = list(ledger.positions)
        self.assertEqual(len(opened), 1)
        eng2, ledger2, _ = self.make(state_dir=self.dir, posts=self.posts)
        self.run_day(eng2, day, start=(17, 0))
        self.assertEqual(len(ledger2.positions), 1)
        self.assertEqual(ledger2.open_positions(), [])

    def test_flat_by_closes_all(self):
        day = self.signal_day()
        eng, ledger, _ = self.make()
        t = dt.datetime(day.year, day.month, day.day, 17, 50, tzinfo=IST)
        self.clock.t = t
        ledger.open("XU030", 1, 1, 10000.0, 1.0, 1e9, dict(SPEC, source="fake"), t, "test")
        self.clock.t = t.replace(minute=55)
        eng.tick(self.clock.t)
        self.assertEqual(ledger.open_positions(), [])
        self.assertEqual(ledger.positions[0]["close_reason"], "seans sonu")

    def test_shadow_contract_logs_only(self):
        day = self.signal_day()
        eng, ledger, state = self.make()
        self.run_day(eng, day)
        self.assertTrue(all(p["symbol"] == "XU030" for p in ledger.positions))
        self.assertTrue(any(e.get("type") == "shadow_signal" and e.get("symbol") == "GOLD"
                            for e in state.journal_tail(200)))


if __name__ == "__main__":
    unittest.main()


class MainTests(unittest.TestCase):
    def test_fake_replay_writes_a_day(self):
        from viop_bot.main import main
        d = tempfile.mkdtemp()
        self.assertEqual(main(["--mode", "viop", "--fake", "--state", d, "--speed", "0"]), 0)
        st = State(d)
        self.assertIn("SABAH RAPORU", st.read("morning", {}).get("text", ""))
        self.assertIn("Gün sonu", st.read("last_card", {}).get("text", ""))

    def test_check_with_fake_feed(self):
        from viop_bot.main import main
        self.assertEqual(main(["--mode", "viop", "--fake", "--check"]), 0)


class WindowsConsole(unittest.TestCase):
    def test_turkish_output_on_cp1252_console(self):
        import io
        import sys
        from viop_bot.main import main
        buf = io.BytesIO()
        fake = io.TextIOWrapper(buf, encoding="cp1252")
        old = sys.stdout
        sys.stdout = fake
        try:
            rc = main(["--mode", "viop", "--fake", "--check"])
            sys.stdout.flush()
        finally:
            sys.stdout = old
        self.assertEqual(rc, 0)
        self.assertIn("Ayar kontrolü", buf.getvalue().decode("utf-8"))
