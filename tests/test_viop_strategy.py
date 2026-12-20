import datetime as dt
import gzip
import json
import os
import unittest

from _load import FIX

from viop_bot.bars import IST, load_yahoo_chart
from viop_bot.backtest import backtest
from viop_bot.config import load_config
from viop_bot.strategy import find_signals, htf_agrees


def fixture_bars():
    with gzip.open(os.path.join(FIX, "viop", "xu030_1h.json.gz"), "rt", encoding="utf-8") as fh:
        return load_yahoo_chart(json.load(fh))


def bar(t, o, c):
    return dict(t=t, o=o, h=max(o, c) + 0.1, l=min(o, c) - 0.1, c=c)


def rising_then_wave(last_close):
    t0 = dt.datetime(2026, 3, 2, 10, 30, tzinfo=IST)
    b, p = [], 100.0
    for k in range(30):
        b.append(bar(t0 + dt.timedelta(hours=k), p, p + 1)); p += 1
    b.append(bar(t0 + dt.timedelta(hours=30), 130.0, 129.5))
    b.append(bar(t0 + dt.timedelta(hours=31), 129.5, 129.0))
    b.append(bar(t0 + dt.timedelta(hours=32), 129.0, last_close))
    return b


class Strategy(unittest.TestCase):
    def test_reproduces_tested_rule_on_fixture(self):
        cfg = load_config(None)
        r = backtest(fixture_bars(), cfg, filters="tested", cost_rt=0.0007, carry_per_day=0.001)
        self.assertEqual(r["n"], 87)
        self.assertEqual(r["wins"], 48)

    def test_whole_wave_required(self):
        st = load_config(None)["strategy"]
        self.assertEqual([s for s in find_signals(rising_then_wave(129.7), st) if s["i"] == 32], [])
        sig = [s for s in find_signals(rising_then_wave(130.2), st) if s["i"] == 32]
        self.assertEqual(len(sig), 1)
        self.assertEqual(sig[0]["side"], 1)

    def test_htf_uses_only_completed_bars(self):
        # a long uptrend, then on the last day a crash inside the still-forming afternoon H4 bar
        b = fixture_bars()
        days = sorted({x["t"].date() for x in b})
        last = [i for i, x in enumerate(b) if x["t"].date() == days[-1]]
        i = [k for k in last if b[k]["t"].hour == 15][0]       # 15:30 bar: afternoon H4 not finished
        before = htf_agrees(b, i, 1, ("H4",))
        crashed = [dict(x) for x in b]
        for k in last:
            if 14 <= crashed[k]["t"].hour <= 15:               # bars inside the forming H4 bar
                crashed[k].update(o=crashed[k]["o"] * 0.9, h=crashed[k]["o"] * 0.9, l=crashed[k]["o"] * 0.8,
                                  c=crashed[k]["o"] * 0.8)
        self.assertEqual(htf_agrees(crashed, i, 1, ("H4",)), before)

    def test_v1_filters_reduce_trades(self):
        cfg = load_config(None)
        r = backtest(fixture_bars(), cfg, filters="v1", cost_rt=0.0007, carry_per_day=0.001)
        self.assertLess(r["n"], 87)
        self.assertGreater(r["n"], 0)


if __name__ == "__main__":
    unittest.main()
