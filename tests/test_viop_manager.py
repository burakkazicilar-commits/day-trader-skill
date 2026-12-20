import datetime as dt
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.bars import IST
from viop_bot.config import load_config
from viop_bot.manager import next_stop, should_flatten


class Manager(unittest.TestCase):
    def setUp(self):
        self.st = load_config(None)["strategy"]

    def test_no_change_before_1r(self):
        self.assertEqual(next_stop(1, 100.0, 96.0, 4.0, 3.0, self.st), 96.0)

    def test_breakeven_at_1r(self):
        st = dict(self.st, lock_after_r=2.0)
        self.assertEqual(next_stop(1, 100.0, 96.0, 4.0, 4.0, st), 100.0)
        self.assertEqual(next_stop(1, 100.0, 96.0, 4.0, 4.0, self.st), 102.0)

    def test_lock_half_of_peak(self):
        self.assertEqual(next_stop(1, 100.0, 96.0, 4.0, 9.0, self.st), 104.5)

    def test_stop_never_loosens(self):
        self.assertEqual(next_stop(1, 100.0, 104.5, 4.0, 6.0, self.st), 104.5)

    def test_short_side_symmetry(self):
        self.assertEqual(next_stop(-1, 100.0, 104.0, 4.0, 9.0, self.st), 95.5)

    def test_flatten_time(self):
        s = load_config(None)["session"]
        self.assertFalse(should_flatten(dt.datetime(2026, 12, 21, 17, 54, tzinfo=IST), s))
        self.assertTrue(should_flatten(dt.datetime(2026, 12, 21, 17, 55, tzinfo=IST), s))


if __name__ == "__main__":
    unittest.main()
