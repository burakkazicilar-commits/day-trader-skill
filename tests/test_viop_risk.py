import datetime as dt
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.bars import IST
from viop_bot.config import load_config
from viop_bot.risk import check_entry, size_contracts

NOW = dt.datetime(2026, 12, 21, 11, 30, tzinfo=IST)


def ctx(**kw):
    c = dict(symbol="XU030", side=1, now=NOW, bias={"direction": "up", "confidence": 70}, htf_ok=True,
             day_card={"trades": 0, "net_tl": 0.0}, open_positions=[], events=[], contracts=1, trade_enabled=True)
    c.update(kw)
    return c


class Risk(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None)

    def test_size_contracts(self):
        self.assertEqual(size_contracts(1000, 40, 10, 1), 1)
        self.assertEqual(size_contracts(1000, 150, 10, 1), 0)
        self.assertEqual(size_contracts(5000, 40, 10, 3), 3)

    def test_passes_when_everything_lines_up(self):
        self.assertEqual(check_entry(ctx(), self.cfg), (True, "GEÇER"))

    def test_never_against_bias(self):
        ok, why = check_entry(ctx(side=-1), self.cfg)
        self.assertFalse(ok)
        self.assertIn("yön", why)
        self.assertFalse(check_entry(ctx(bias={"direction": "neutral", "confidence": 90}), self.cfg)[0])
        self.assertFalse(check_entry(ctx(bias={"direction": "up", "confidence": 40}), self.cfg)[0])

    def test_higher_timeframe_must_agree(self):
        self.assertFalse(check_entry(ctx(htf_ok=False), self.cfg)[0])

    def test_daily_loss_limit_blocks_after_loss(self):
        ok, why = check_entry(ctx(day_card={"trades": 1, "net_tl": -5000.0}), self.cfg)
        self.assertFalse(ok)
        self.assertIn("zarar", why)

    def test_event_blackout(self):
        ev = [NOW.replace(hour=14, minute=0)]
        self.assertFalse(check_entry(ctx(now=NOW.replace(hour=13, minute=45), events=ev), self.cfg)[0])
        self.assertTrue(check_entry(ctx(now=NOW.replace(hour=14, minute=31), events=ev), self.cfg)[0])

    def test_time_window(self):
        self.assertFalse(check_entry(ctx(now=NOW.replace(hour=10, minute=0)), self.cfg)[0])
        self.assertFalse(check_entry(ctx(now=NOW.replace(hour=17, minute=1)), self.cfg)[0])

    def test_trades_per_day_and_one_position(self):
        self.assertFalse(check_entry(ctx(day_card={"trades": 2, "net_tl": 0.0}), self.cfg)[0])
        self.assertFalse(check_entry(ctx(open_positions=[{"symbol": "XU030"}]), self.cfg)[0])

    def test_zero_contracts_blocked(self):
        self.assertFalse(check_entry(ctx(contracts=0), self.cfg)[0])

    def test_shadow_contract_never_passes(self):
        ok, why = check_entry(ctx(trade_enabled=False), self.cfg)
        self.assertFalse(ok)
        self.assertIn("gölge", why)


if __name__ == "__main__":
    unittest.main()
