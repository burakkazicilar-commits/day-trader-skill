import datetime as dt
import unittest

import _load  # noqa: F401

from viop_bot.daily_feed import YahooDaily, is_complete, session_date

U = dt.timezone.utc


def ts(*a):
    return int(dt.datetime(*a, tzinfo=U).timestamp())


def chart(rows, price=1.0):
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price}, "timestamp": [r[0] for r in rows],
                                  "indicators": {"quote": [{k: [r[i] for r in rows] for i, k in
                                                            enumerate(("open", "high", "low", "close"), 1)}]}}]}}


class SessionDates(unittest.TestCase):
    def test_crypto_day_is_utc(self):
        self.assertEqual(session_date(dt.datetime(2026, 12, 31, 23, 59, tzinfo=U), "crypto"), dt.date(2026, 12, 31))

    def test_cme_day_rolls_at_six_pm_new_york(self):
        self.assertEqual(session_date(dt.datetime(2026, 12, 29, 22, 30, tzinfo=U), "cme"), dt.date(2026, 12, 29))
        self.assertEqual(session_date(dt.datetime(2026, 12, 29, 23, 30, tzinfo=U), "cme"), dt.date(2026, 12, 30))
        self.assertEqual(session_date(dt.datetime(2026, 7, 1, 22, 30, tzinfo=U), "cme"), dt.date(2026, 7, 2))  # yaz saati
        self.assertEqual(session_date(dt.datetime(2027, 1, 3, 23, 30, tzinfo=U), "cme"), dt.date(2027, 1, 4))  # pazar

    def test_completion(self):
        self.assertFalse(is_complete(dt.date(2026, 12, 30), dt.datetime(2026, 12, 30, 21, 0, tzinfo=U), "cme"))
        self.assertTrue(is_complete(dt.date(2026, 12, 30), dt.datetime(2026, 12, 30, 22, 20, tzinfo=U), "cme"))
        self.assertFalse(is_complete(dt.date(2026, 12, 30), dt.datetime(2026, 12, 30, 23, 59, tzinfo=U), "crypto"))
        self.assertTrue(is_complete(dt.date(2026, 12, 30), dt.datetime(2026, 12, 31, 0, 10, tzinfo=U), "crypto"))


class Feed(unittest.TestCase):
    INST = {"BTC": {"yahoo": "BTC-USD", "session": "crypto"}}

    def test_missing_yesterday_is_rebuilt_from_hours(self):
        now = dt.datetime(2027, 1, 1, 6, 0, tzinfo=U)
        daily = chart([(ts(2026, 12, 30), 10, 12, 9, 11), (ts(2026, 12, 31), None, None, None, None),
                       (ts(2027, 1, 1, 6), 13, 14, 12.5, 13.5)], 13.5)
        hours = chart([(ts(2026, 12, 31, h), 11 + h / 100, 15 if h == 5 else 12, 8 if h == 9 else 10, 12.9)
                       for h in range(24)])
        f = YahooDaily(self.INST, fetch=lambda u: hours if "interval=1h" in u else daily)
        b = f.bars("BTC", now)
        self.assertEqual([x["d"].isoformat() for x in b], ["2026-12-30", "2026-12-31", "2027-01-01"])
        self.assertEqual((b[1]["o"], b[1]["h"], b[1]["l"], b[1]["c"]), (11.0, 15, 8, 12.9))
        self.assertEqual([x["complete"] for x in b], [True, True, False])
        self.assertEqual(f.price("BTC"), 13.5)

    def test_still_missing_day_stops_the_list_before_it(self):
        now = dt.datetime(2027, 1, 1, 6, 0, tzinfo=U)
        daily = chart([(ts(2026, 12, 30), 10, 12, 9, 11), (ts(2026, 12, 31), None, None, None, None),
                       (ts(2027, 1, 1, 6), 13, 14, 12.5, 13.5)])
        f = YahooDaily(self.INST, fetch=lambda u: chart([]) if "interval=1h" in u else daily)
        self.assertEqual([x["d"].isoformat() for x in f.bars("BTC", now)], ["2026-12-30"])

    def test_old_hole_is_ignored(self):
        now = dt.datetime(2027, 1, 1, 6, 0, tzinfo=U)
        daily = chart([(ts(2026, 12, 1), None, None, None, None), (ts(2026, 12, 31), 10, 12, 9, 11),
                       (ts(2027, 1, 1, 6), 13, 14, 12.5, 13.5)])
        f = YahooDaily(self.INST, fetch=lambda u: daily)
        self.assertEqual(len(f.bars("BTC", now)), 2)

    def test_answers_are_cached_for_a_minute(self):
        calls = []
        daily = chart([(ts(2027, 1, 1, 6), 13, 14, 12.5, 13.5)])
        f = YahooDaily(self.INST, fetch=lambda u: calls.append(u) or daily)
        t = dt.datetime(2027, 1, 1, 6, 0, tzinfo=U)
        f.bars("BTC", t)
        f.bars("BTC", t + dt.timedelta(seconds=20))
        self.assertEqual(len(calls), 1)
        f.bars("BTC", t + dt.timedelta(seconds=70))
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
