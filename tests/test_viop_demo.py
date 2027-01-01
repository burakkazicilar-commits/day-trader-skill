import datetime as dt
import os
import tempfile
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.bars import IST
from viop_bot.demo import demo_feed
from viop_bot.main import main
from viop_bot.state import State


class Clock:
    t = None

    def __call__(self):
        return self.t


class Demo(unittest.TestCase):
    def test_demo_price_moves_every_five_minutes(self):
        c = Clock()
        f = demo_feed(c)
        c.t = dt.datetime(2026, 12, 7, 11, 35, tzinfo=IST)
        a = f.last_price("XU030")
        c.t = dt.datetime(2026, 12, 7, 12, 25, tzinfo=IST)
        b = f.last_price("XU030")
        self.assertIsNotNone(a)
        self.assertNotEqual(a, b)   # inside one hour bar, the 5-minute price has moved

    def test_snapshot_has_intraday_chart_with_trade(self):
        d = tempfile.mkdtemp()
        self.assertEqual(main(["--mode", "viop", "--fake", "--day", "2026-12-07", "--state", d, "--speed", "0"]), 0)
        chart = State(d).office_snapshot()["chart"]
        x = chart["XU030"]
        self.assertGreaterEqual(len(x["bars"]), 7)
        self.assertEqual(x["bars"][0]["t"][:10], "2026-12-07")
        self.assertEqual(len(x["trades"]), 1)
        self.assertIn("entry", x["trades"][0])
        self.assertIn("exit", x["trades"][0])
        self.assertIn("now", chart)


if __name__ == "__main__":
    unittest.main()
