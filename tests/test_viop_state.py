import datetime as dt
import json
import os
import tempfile
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.bars import IST
from viop_bot.config import load_config
from viop_bot.fake_feed import FakeFeed
from viop_bot.notify import send_telegram
from viop_bot.scorekeeper import evaluate_day, hit_rate, record_forecast
from viop_bot.state import State


def day_bars(day, close):
    return [dict(t=dt.datetime(day.year, day.month, day.day, h, 30, tzinfo=IST), o=close, h=close + 1, l=close - 1, c=close)
            for h in range(10, 18)]


class StateTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.s = State(self.d)

    def test_atomic_write_and_read(self):
        self.s.write("x", {"a": 1})
        self.assertEqual(self.s.read("x", None), {"a": 1})
        self.assertEqual(self.s.read("missing", {"d": 0}), {"d": 0})
        self.assertFalse(any(f.endswith(".tmp") for f in os.listdir(self.d)))

    def test_journal_strips_secrets(self):
        self.s.append_journal({"type": "x", "api_key": "sk", "telegram_token": "t", "detail": {"password": "p", "ok": 1}})
        with open(os.path.join(self.d, "journal.jsonl"), encoding="utf-8") as fh:
            ev = json.loads(fh.readline())
        self.assertNotIn("api_key", ev)
        self.assertNotIn("telegram_token", ev)
        self.assertEqual(ev["detail"], {"ok": 1})
        self.assertIn("ts", ev)

    def test_office_snapshot_keys(self):
        self.s.set_desk("news", "working", "Haberleri okuyorum")
        snap = self.s.office_snapshot()
        for k in ("desks", "day_card", "bias", "report", "positions", "journal", "hit_rate", "updated"):
            self.assertIn(k, snap)
        self.assertEqual(snap["desks"]["news"]["status"], "working")

    def test_telegram_disabled_is_noop(self):
        calls = []
        self.assertFalse(send_telegram("x", load_config(None), post=lambda *a: calls.append(a)))
        self.assertEqual(calls, [])

    def test_telegram_missing_env_is_noop(self):
        cfg = load_config(None)
        cfg["telegram"]["enabled"] = True
        calls = []
        self.assertFalse(send_telegram("x", cfg, post=lambda *a: calls.append(a), env={}))
        self.assertEqual(calls, [])
        self.assertTrue(send_telegram("x", cfg, post=lambda *a: calls.append(a) or True,
                                      env={"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}))
        self.assertEqual(len(calls), 1)

    def test_hit_rate(self):
        days = [dt.date(2026, 12, d) for d in (14, 15, 16, 17)]
        bars = day_bars(days[0], 100) + day_bars(days[1], 101) + day_bars(days[2], 102) + day_bars(days[3], 101)
        feed = FakeFeed({"XU030": bars}, {})
        for d, f in zip(days[1:], ("up", "down", "neutral")):
            record_forecast(self.s, d, {"XU030": {"direction": f, "confidence": 70}})
            evaluate_day(self.s, d, feed, dt.datetime(d.year, d.month, d.day, 18, 30, tzinfo=IST))
        hr = hit_rate(self.s)
        self.assertEqual((hr["XU030"]["hits"], hr["XU030"]["total"]), (1, 2))
        self.assertAlmostEqual(hr["XU030"]["rate"], 0.5)


if __name__ == "__main__":
    unittest.main()
