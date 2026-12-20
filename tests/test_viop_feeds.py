import datetime as dt
import gzip
import json
import os
import sys
import unittest
from unittest import mock

from _load import FIX

from viop_bot.bars import IST
from viop_bot.config import load_config
from viop_bot.fake_feed import FakeFeed
from viop_bot.feeds import FeedUnavailable, MT5Feed, YahooFeed, parse_contract_expiry, pick_contract


def h1(hour, c=100.0, day=21):
    return dict(t=dt.datetime(2026, 12, day, hour, 0, tzinfo=IST), o=c, h=c + 1, l=c - 1, c=c)


class Feeds(unittest.TestCase):
    def test_feed_drops_forming_bar(self):
        f = FakeFeed({"XU030": [h1(13), h1(14)]}, {"XU030": {"multiplier": 10.0, "tick": 0.25, "source": "fake"}})
        at_1430 = f.closed_bars("XU030", "H1", 10, dt.datetime(2026, 12, 21, 14, 30, tzinfo=IST))
        self.assertEqual([b["t"].hour for b in at_1430], [13])
        at_15 = f.closed_bars("XU030", "H1", 10, dt.datetime(2026, 12, 21, 15, 0, tzinfo=IST))
        self.assertEqual([b["t"].hour for b in at_15], [13, 14])

    def test_parse_contract_expiry(self):
        self.assertEqual(parse_contract_expiry("F_XU0301226"), dt.date(2026, 12, 31))
        self.assertEqual(parse_contract_expiry("F_XU0300227"), dt.date(2027, 2, 26))

    def test_resolve_front_month_and_roll(self):
        codes = ["F_XU0300227", "F_XU0301226"]
        self.assertEqual(pick_contract(codes, dt.date(2026, 12, 28), 2), "F_XU0301226")
        self.assertEqual(pick_contract(codes, dt.date(2026, 12, 29), 2), "F_XU0300227")

    def test_yahoo_feed_parses_fixture(self):
        with gzip.open(os.path.join(FIX, "viop", "xu030_1h.json.gz"), "rt", encoding="utf-8") as fh:
            raw = json.load(fh)
        f = YahooFeed(load_config(None), fetch=lambda url: raw)
        bars = f.closed_bars("XU030", "H1", 50, dt.datetime(2027, 1, 5, 12, 0, tzinfo=IST))
        self.assertEqual(len(bars), 50)
        self.assertTrue(all(b["t"].hour >= 10 for b in bars))
        spec = f.contract_spec("XU030")
        self.assertEqual((spec["multiplier"], spec["source"]), (10.0, "config"))
        self.assertEqual(f.last_price("XU030"), bars[-1]["c"])

    def test_mt5_missing_raises_unavailable(self):
        with mock.patch.dict(sys.modules, {"MetaTrader5": None}):
            with self.assertRaises(FeedUnavailable):
                MT5Feed(load_config(None))


if __name__ == "__main__":
    unittest.main()
