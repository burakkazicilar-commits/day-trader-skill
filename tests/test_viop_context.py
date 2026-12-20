import datetime as dt
import os
import unittest

from _load import FIX

from viop_bot.bars import IST
from viop_bot.calendar import events_for
from viop_bot.config import load_config
from viop_bot.context import market_context
from viop_bot.fake_feed import FakeFeed
from viop_bot.news import fetch_headlines

NOW = dt.datetime(2026, 12, 21, 9, 0, tzinfo=IST)


def rss(url):
    with open(os.path.join(FIX, "viop", "sample_rss.xml"), encoding="utf-8") as fh:
        return fh.read()


def uptrend_days(n=40):
    out, p = [], 10000.0
    start = dt.date(2026, 10, 1)
    d = start
    while len({b["t"].date() for b in out}) < n:
        if d.weekday() < 5:
            for h in range(10, 18):
                out.append(dict(t=dt.datetime(d.year, d.month, d.day, h, 30, tzinfo=IST), o=p, h=p + 15, l=p - 5, c=p + 10))
                p += 10
        d += dt.timedelta(days=1)
    return out


class Context(unittest.TestCase):
    def test_headlines_last_24h_only(self):
        items = fetch_headlines(["u1"], NOW, rss)
        self.assertEqual([i["title"] for i in items], ["TCMB faiz kararını açıkladı", "Borsa güne yükselişle başladı"])

    def test_failed_feed_is_skipped(self):
        def fetch(url):
            if url == "bad":
                raise OSError("down")
            return rss(url)
        self.assertEqual(len(fetch_headlines(["bad", "good"], NOW, fetch)), 2)

    def test_duplicate_titles_removed(self):
        self.assertEqual(len(fetch_headlines(["a", "b"], NOW, rss)), 2)

    def test_events_include_expiry(self):
        names = [e["name"] for e in events_for(dt.date(2027, 2, 26))]
        self.assertTrue(any("vade sonu" in n for n in names), names)
        self.assertEqual(events_for(dt.date(2027, 2, 25)), [])

    def test_events_include_tcmb(self):
        ev = events_for(dt.date(2027, 1, 21))
        self.assertTrue(any("TCMB" in e["name"] for e in ev))
        self.assertEqual(ev[0]["time"].hour, 14)

    def test_market_context_with_fake_feed(self):
        feed = FakeFeed({"XU030": uptrend_days()}, {})
        def no_net(url):
            raise OSError("offline")
        ctx = market_context(feed, NOW, load_config(None), fetch=no_net, keys=("XU030",))
        x = ctx["XU030"]
        self.assertEqual(x["daily_trend"], 1)
        self.assertTrue(x["sma20_above"])
        self.assertIsNotNone(x["prev_close"])
        self.assertIsNone(ctx["_overnight"]["es_pct"])


if __name__ == "__main__":
    unittest.main()
