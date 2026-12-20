import datetime as dt
import os
import tempfile
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.bars import IST
from viop_bot.config import load_config
from viop_bot.paper import PaperLedger

SPEC = {"multiplier": 10.0, "tick": 0.25, "source": "config"}
T = dt.datetime(2026, 12, 21, 11, 30, tzinfo=IST)


def bar(o, h, l, c, hour=12):
    return dict(t=T.replace(hour=hour), o=o, h=h, l=l, c=c)


class Paper(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.path = os.path.join(self.d, "ledger.json")
        self.cfg = load_config(None)["paper"]
        self.L = PaperLedger(self.path, self.cfg)

    def test_fees_per_side(self):
        self.assertAlmostEqual(self.L.fees_tl(139000), 78.535, places=2)

    def test_long_trade_net_pnl(self):
        p = self.L.open("XU030", 1, 1, 13900.0, 13800.0, 14100.0, SPEC, T, "test")
        self.assertEqual(p["entry"], 13900.25)
        c = self.L.close(p["id"], 14000.0, T.replace(hour=15), "test")
        self.assertEqual(c["exit"], 13999.75)
        self.assertAlmostEqual(c["gross_tl"], 995.0)
        fees = self.L.fees_tl(13900.25 * 10) + self.L.fees_tl(13999.75 * 10)
        self.assertAlmostEqual(c["net_tl"], 995.0 - fees, places=6)

    def test_same_bar_stop_wins(self):
        p = self.L.open("XU030", 1, 1, 13900.0, 13800.0, 14000.0, SPEC, T, "test")
        c = self.L.check_bar(p["id"], bar(13900, 14050, 13790, 13950))
        self.assertEqual(c["reason"], "stop")
        self.assertEqual(c["exit"], 13800.0 - 0.25)

    def test_gap_through_stop_fills_at_open(self):
        p = self.L.open("XU030", 1, 1, 13900.0, 13800.0, 14100.0, SPEC, T, "test")
        c = self.L.check_bar(p["id"], bar(13750, 13760, 13700, 13720))
        self.assertEqual(c["exit"], 13750.0 - 0.25)

    def test_target_fills_at_target(self):
        p = self.L.open("XU030", -1, 1, 13900.0, 14000.0, 13700.0, SPEC, T, "test")
        c = self.L.check_bar(p["id"], bar(13800, 13820, 13690, 13710))
        self.assertEqual(c["reason"], "hedef")
        self.assertEqual(c["exit"], 13700.0 + 0.25)

    def test_day_card_and_persistence(self):
        a = self.L.open("XU030", 1, 1, 13900.0, 13800.0, 14100.0, SPEC, T, "a")
        self.L.close(a["id"], 14000.0, T.replace(hour=13), "x")
        b = self.L.open("XU030", 1, 1, 14000.0, 13900.0, 14200.0, SPEC, T.replace(hour=14), "b")
        self.L.close(b["id"], 13950.0, T.replace(hour=16), "x")
        card = self.L.day_card(T.date())
        again = PaperLedger(self.path, self.cfg).day_card(T.date())
        self.assertEqual(card, again)
        self.assertEqual(card["trades"], 2)
        self.assertEqual(card["wins"], 1)
        loss = -(13950.0 - 0.25 - 14000.25) * 10 + self.L.fees_tl(14000.25 * 10) + self.L.fees_tl(13949.75 * 10)
        self.assertAlmostEqual(card["max_dd_tl"], loss, places=6)
        self.assertAlmostEqual(card["equity_tl"], 50000 + card["cum_net_tl"], places=6)
        self.assertEqual(self.L.open_positions(), [])


if __name__ == "__main__":
    unittest.main()
