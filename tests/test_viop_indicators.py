import datetime as dt
import gzip
import json
import os
import unittest

from _load import FIX

from viop_bot.bars import IST, load_yahoo_chart, to_daily, to_h4
from viop_bot.indicators import atr, supertrend


def fixture_bars():
    with gzip.open(os.path.join(FIX, "viop", "xu030_1h.json.gz"), "rt", encoding="utf-8") as fh:
        return load_yahoo_chart(json.load(fh))


def mk(t, o, h, l, c):
    return dict(t=t, o=o, h=h, l=l, c=c)


class Indicators(unittest.TestCase):
    def test_fixture_loads_session_bars(self):
        b = fixture_bars()
        self.assertTrue(all(x["t"].hour >= 10 for x in b))
        self.assertEqual(len(b), 5531)
        self.assertEqual(b[0]["t"].utcoffset(), dt.timedelta(hours=3))

    def test_atr_matches_reference(self):
        t = dt.datetime(2026, 1, 5, 10, 30, tzinfo=IST)
        b = [mk(t, 10, 11, 9, 10.5), mk(t, 10.5, 12, 10, 11), mk(t, 11, 11.5, 10.5, 11)]
        self.assertEqual(atr(b, 2), [2.0, 2.0, 1.5])

    def test_supertrend_flips_on_breakdown(self):
        t = dt.datetime(2026, 1, 5, 10, 30, tzinfo=IST)
        b, p = [], 100.0
        for _ in range(30):
            b.append(mk(t, p, p + 1.2, p - 0.2, p + 1)); p += 1
        for _ in range(10):
            b.append(mk(t, p, p + 0.2, p - 4.2, p - 4)); p -= 4
        st = supertrend(b, 10, 3.0)
        self.assertEqual(st[29], 1)
        self.assertEqual(st[39], -1)

    def test_to_h4_two_bars_per_day(self):
        b = fixture_bars()
        day = b[0]["t"].date()
        one = [x for x in b if x["t"].date() == day]
        h4 = to_h4(one)
        morning = [x for x in one if x["t"].hour < 14]
        self.assertEqual(len(h4), 2)
        self.assertEqual(h4[0]["h"], max(x["h"] for x in morning))
        self.assertEqual(h4[1]["c"], one[-1]["c"])

    def test_to_daily_one_bar_per_day(self):
        b = fixture_bars()[:40]
        d = to_daily(b)
        self.assertEqual(len(d), len({x["t"].date() for x in b}))
        self.assertEqual(d[0]["o"], b[0]["o"])


if __name__ == "__main__":
    unittest.main()
