import copy
import datetime as dt
import os
import tempfile
import unittest

import _load  # noqa: F401

from viop_bot.bars import IST
from viop_bot.config import load_config, validate
from viop_bot.daily_book import Book
from viop_bot.daily_engine import PortfolioEngine
from viop_bot.state import State

D0 = dt.date(2026, 9, 1)


class Feed:
    """Bars by instrument; `now` decides which day is complete (all on UTC days here)."""
    name = "fake"

    def __init__(self, rows):
        self.rows, self.fail = rows, set()

    def bars(self, key, now):
        if key in self.fail:
            raise OSError("ağ yok")
        today = now.astimezone(dt.timezone.utc).date()
        return [dict(b, complete=b["d"] < today) for b in self.rows[key] if b["d"] <= today]

    def price(self, key):
        return self.rows[key][-1]["c"]


def flat(n, px=100.0):
    return [dict(d=D0 + dt.timedelta(days=i), o=px, h=px + 1, l=px - 1, c=px) for i in range(n)]


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.dir, self.posts = tempfile.mkdtemp(), []
        self.cfg = load_config(None)
        self.cfg["telegram"]["enabled"] = True
        self.rows = {k: flat(70) for k in self.cfg["portfolio"]["instruments"]}
        self.feed = Feed(self.rows)
        self.asked = []

    def engine(self, ask=None):
        st = State(self.dir)
        return PortfolioEngine(self.cfg, self.feed, st, Book(os.path.join(self.dir, "book.json"), 200000), ask=ask,
                               rss_fetch=lambda u: (_ for _ in ()).throw(OSError()),
                               post=lambda u, d: self.posts.append(d["text"]) or True,
                               env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"})

    def now(self, i, h=12, m=0):
        d = D0 + dt.timedelta(days=i)
        return dt.datetime(d.year, d.month, d.day, h, m, tzinfo=dt.timezone.utc).astimezone(IST)

    def set_bar(self, key, i, o, h, l, c):  # noqa: E741
        self.rows[key] = [b for b in self.rows[key] if b["d"] < D0 + dt.timedelta(days=i)]
        self.rows[key].append(dict(d=D0 + dt.timedelta(days=i), o=o, h=h, l=l, c=c))

    def test_first_run_opens_nothing_even_after_a_break(self):
        self.set_bar("BTC", 60, 100, 110, 99, 108)
        e = self.engine()
        e.tick(self.now(60))
        e.tick(self.now(60, 13))
        self.assertEqual(e.book.positions, {})

    def test_live_break_opens_once_with_three_thousand_tl_risk(self):
        e = self.engine()
        e.tick(self.now(60))
        self.set_bar("BTC", 61, 100, 103, 99.5, 102)
        e.tick(self.now(61))
        e.tick(self.now(61, 13))
        p = e.book.positions["BTC"]
        self.assertEqual((p["side"], p["entry"]), (1, 101))
        self.assertAlmostEqual(p["risk_tl"], 3000)
        self.assertEqual(sum("ALIŞ" in x for x in self.posts), 1)

    def test_restart_keeps_the_position_and_days_off_are_replayed(self):
        e = self.engine()
        e.tick(self.now(60))
        self.set_bar("BTC", 61, 100, 103, 99.5, 102)
        e.tick(self.now(61))
        for i, (o, h, l, c) in enumerate([(102, 104, 101.5, 103), (103, 104, 90, 91), (91, 92, 90.5, 91)], 62):
            self.rows["BTC"].append(dict(d=D0 + dt.timedelta(days=i), o=o, h=h, l=l, c=c))
        e2 = self.engine()                     # bilgisayar iki gün kapalıydı
        e2.tick(self.now(64))
        self.assertEqual(len([c for c in e2.book.closed if c["key"] == "BTC" and c["side"] > 0]), 1)
        self.assertEqual(e2.book.closed[0]["closed"], (D0 + dt.timedelta(days=63)).isoformat())

    def test_ibs_signal_buys_next_open(self):
        e = self.engine()
        e.tick(self.now(60))
        self.set_bar("SP500", 61, 100, 100.5, 97, 97.1)
        e.tick(self.now(61))
        self.assertNotIn("SP500", e.book.positions)
        self.rows["SP500"].append(dict(d=D0 + dt.timedelta(days=62), o=97.4, h=98, l=97.2, c=97.9))
        e.tick(self.now(62))
        self.assertEqual(e.book.positions["SP500"]["entry"], 97.4)
        self.assertLess(e.book.positions["SP500"]["stop"], 97.4)

    def test_one_broken_market_does_not_stop_the_others(self):
        e = self.engine()
        e.tick(self.now(60))
        self.feed.fail.add("ETH")
        self.set_bar("BTC", 61, 100, 103, 99.5, 102)
        e.tick(self.now(61))
        self.assertIn("BTC", e.book.positions)
        self.assertEqual(sum(j["type"] == "feed_error" for j in e.state.journal_tail(50)), 1)
        e.tick(self.now(61, 12, 1))
        self.assertEqual(sum(j["type"] == "feed_error" for j in e.state.journal_tail(50)), 1)   # saatte bir yazılır

    def test_morning_report_and_day_card_once_a_day(self):
        e = self.engine()
        for h in (5, 6, 7, 15, 16):           # 08:00, 09:00, 10:00, 18:00, 19:00 İstanbul
            e.tick(self.now(60, h))
        self.assertEqual(sum("SABAH RAPORU" in x for x in self.posts), 1)
        cards = [x for x in self.posts if "GÜN SONU KARTI" in x]
        self.assertEqual(len(cards), 1)
        self.assertIn("200.000 TL", cards[0])

    def test_claude_comment_never_changes_trades_and_may_fail(self):
        def ask(system, text, schema):
            self.asked.append(text)
            return {"yorum": "Bugün sakin."}
        e = self.engine(ask)
        e.tick(self.now(60, 7))
        self.assertIn("Bugün sakin.", "\n".join(self.posts))
        self.assertEqual(e.book.positions, {})
        self.dir, self.posts = tempfile.mkdtemp(), []
        e = self.engine(lambda *a: (_ for _ in ()).throw(RuntimeError("limit")))
        e.tick(self.now(60, 7))
        self.assertTrue(any("SABAH RAPORU" in x for x in self.posts))

    def test_snapshot_for_the_office(self):
        e = self.engine()
        e.tick(self.now(60))
        self.set_bar("BTC", 61, 100, 103, 99.5, 102)
        e.tick(self.now(61))
        s = e.state.office_snapshot()["portfolio"]
        self.assertEqual([i["key"] for i in s["instruments"]], ["BTC", "ETH", "SP500", "NASDAQ"])
        b = s["instruments"][0]
        self.assertTrue(b["pos"] and len(b["bars"]) > 30)
        self.assertGreater(b["pos"]["live_tl"], 0)
        self.assertAlmostEqual(s["equity"], 200000 + b["pos"]["live_tl"], delta=1)
        self.assertIn("buy", s["instruments"][1]["levels"])

    def test_config_refuses_a_rule_without_stop(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["portfolio"]["rules"]["ibs"]["stop_atr"] = 0
        self.assertTrue(any("stop" in x for x in validate(cfg)))


if __name__ == "__main__":
    unittest.main()
