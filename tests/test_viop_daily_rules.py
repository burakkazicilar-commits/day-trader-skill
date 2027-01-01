import datetime as dt
import unittest

import _load  # noqa: F401

from viop_bot.daily_book import Book
from viop_bot.daily_rules import atr, ibs, new_slot, step

T = {"kind": "turtle", "entry_days": 20, "exit_days": 10, "stop_atr": 2.0, "atr_days": 20}
B = {"kind": "ibs", "entry_below": 0.10, "exit_above": 0.75, "stop_atr": 3.0, "atr_days": 20}
D0 = dt.date(2026, 1, 1)


def flat(n=40, px=100.0):
    return [dict(d=D0 + dt.timedelta(days=i), o=px, h=px + 1, l=px - 1, c=px) for i in range(n)]


def bar(hist, o, h, l, c):  # noqa: E741
    return dict(d=hist[-1]["d"] + dt.timedelta(days=1), o=o, h=h, l=l, c=c)


class TurtleRule(unittest.TestCase):
    def test_breakout_fills_at_the_level_with_two_atr_stop(self):
        h, s = flat(), new_slot()
        ev = step(s, h, bar(h, 100, 103, 99.5, 102.5), T, True)
        self.assertEqual([e["type"] for e in ev], ["open"])
        self.assertEqual((ev[0]["side"], ev[0]["price"]), (1, 101))
        self.assertAlmostEqual(ev[0]["stop"], 101 - 2 * atr(h, 20)[-1])

    def test_gap_open_fills_at_the_open(self):
        h, s = flat(), new_slot()
        self.assertEqual(step(s, h, bar(h, 104, 106, 103.5, 105), T, True)[0]["price"], 104)

    def test_short_side(self):
        h, s = flat(), new_slot()
        ev = step(s, h, bar(h, 100, 100.5, 97.5, 98), T, True)
        self.assertEqual((ev[0]["side"], ev[0]["price"]), (-1, 99))

    def test_partial_bar_is_idempotent(self):
        h, s = flat(), new_slot()
        b = bar(h, 100, 102, 99.5, 101.5)
        self.assertEqual(len(step(s, h, b, T, False)), 1)
        self.assertEqual(step(s, h, b, T, False), [])
        self.assertEqual(step(s, h, b, T, True), [])

    def test_low_before_the_live_entry_does_not_stop_it(self):
        h, s = flat(), new_slot()
        b = bar(h, 100, 102, 99.2, 101.5)
        step(s, h, b, T, False)
        s["pos"]["stop"] = 99.5                      # the day's low (99.2) came before the entry
        self.assertEqual(step(s, h, b, T, False), [])
        self.assertEqual(step(s, h, b, T, True), [])

    def test_ten_day_low_exit_and_no_reentry_same_day(self):
        h, s = flat(), new_slot()
        b = bar(h, 100, 103, 99.5, 102.5)
        step(s, h, b, T, True)
        h = h + [b]
        s["pos"]["stop"] = 90
        ev = step(s, h, bar(h, 100, 100, 98, 98.5), T, True)
        self.assertEqual([e["type"] for e in ev], ["close"])
        self.assertEqual(ev[0]["price"], 99)          # 10 günün dibi
        self.assertIsNone(s["pos"])

    def test_start_day_breakout_is_skipped(self):
        h, s = flat(), new_slot()
        b = bar(h, 100, 103, 99.5, 102.5)
        s["skip"] = b["d"]
        self.assertEqual(step(s, h, b, T, False), [])


class IbsRule(unittest.TestCase):
    def test_signal_then_entry_next_open_with_three_atr_stop(self):
        h, s = flat(), new_slot()
        weak = bar(h, 100, 100.5, 97, 97.1)
        self.assertLess(ibs(weak), .1)
        self.assertEqual(step(s, h, weak, B, True)[0]["type"], "signal")
        h = h + [weak]
        ev = step(s, h, bar(h, 97.5, 98, 97.2, 97.6), B, False)
        self.assertEqual((ev[0]["type"], ev[0]["side"], ev[0]["price"]), ("open", 1, 97.5))
        self.assertAlmostEqual(ev[0]["stop"], 97.5 - 3 * atr(h, 20)[-1])

    def test_strong_close_exits_next_open(self):
        h, s = flat(), new_slot()
        s["pos"] = dict(side=1, entry=98.0, stop=90.0, opened=h[-1]["d"])
        strong = bar(h, 98, 101, 98, 100.8)
        self.assertEqual(step(s, h, strong, B, True)[0]["type"], "signal")
        h = h + [strong]
        ev = step(s, h, bar(h, 101, 101.5, 100.8, 101.2), B, False)
        self.assertEqual((ev[0]["type"], ev[0]["price"]), ("close", 101))

    def test_stop_gap_fills_at_open(self):
        h, s = flat(), new_slot()
        s["pos"] = dict(side=1, entry=98.0, stop=95.0, opened=h[-1]["d"])
        ev = step(s, h, bar(h, 93, 94, 92, 92.1), B, True)
        self.assertEqual((ev[0]["type"], ev[0]["price"], ev[0]["reason"]), ("close", 93, "stop"))
        self.assertEqual(s["pending"], "entry")       # stoptan sonra yeni sinyal olabilir

    def test_signal_disappears_if_not_weak(self):
        h, s = flat(), new_slot()
        self.assertEqual(step(s, h, bar(h, 100, 101, 99, 100), B, True), [])
        self.assertIsNone(s["pending"])


class BookTests(unittest.TestCase):
    def setUp(self):
        self.inst = {"cost_per_side_pct": 0.06, "carry_long_pct": 8.0}

    def test_loss_at_stop_is_the_risk_including_costs(self):
        b = Book(None, 200000)
        p = b.open("BTC", "turtle", 1, 100.0, 95.0, D0, 1.5, 100.0, self.inst)
        b.close("BTC", 95.0, D0, "stop", self.inst)
        self.assertAlmostEqual(p["risk_tl"], 3000)
        self.assertAlmostEqual(b.closed[0]["pnl_tl"], -3000, delta=2)
        self.assertAlmostEqual(b.equity(), 197000, delta=2)

    def test_notional_cap(self):
        b = Book(None, 200000)
        self.assertEqual(b.open("BTC", "turtle", 1, 100.0, 99.9, D0, 1.5, 100.0, self.inst)["notional_tl"], 200000)

    def test_long_pays_carry_short_does_not(self):
        b = Book(None, 200000)
        b.open("BTC", "turtle", 1, 100.0, 90.0, D0, 1.5, 100.0, self.inst)
        b.close("BTC", 100.0, D0 + dt.timedelta(days=36, hours=0), "x", self.inst)
        b.open("BTC", "turtle", -1, 100.0, 110.0, D0, 1.5, 100.0, self.inst)
        b.close("BTC", 100.0, D0 + dt.timedelta(days=36), "x", self.inst)
        self.assertLess(b.closed[0]["pnl_tl"], b.closed[1]["pnl_tl"])
        self.assertEqual(b.closed[1]["carry_tl"], 0)


if __name__ == "__main__":
    unittest.main()
