import datetime as dt
import os
import tempfile
import unittest

import _load  # noqa: F401
from test_viop_engine import BARS, SPEC, Clock, analyst_client, no_net

from viop_bot.appetite import plan
from viop_bot.backtest import backtest
from viop_bot.bars import IST
from viop_bot.board import convene, decide
from viop_bot.config import load_config, validate
from viop_bot.engine import Engine
from viop_bot.fake_feed import FakeFeed
from viop_bot.paper import PaperLedger
from viop_bot.risk import check_entry
from viop_bot.state import State

CFG = load_config(None)


def votes(bull="evet", bear="evet", risk="evet"):
    return {"bull": {"vote": bull, "reason": "b"}, "bear": {"vote": bear, "reason": "a"},
            "risk": {"vote": risk, "reason": "r"}, "summary": "s"}


class AppetiteTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(plan({"direction": "up", "confidence": 80}, CFG)["level"], "high")
        self.assertEqual(plan({"direction": "up", "confidence": 80}, CFG)["max_trades"], 2)
        self.assertEqual(plan({"direction": "down", "confidence": 60}, CFG)["level"], "normal")
        self.assertEqual(plan({"direction": "down", "confidence": 60}, CFG)["max_trades"], 1)
        p = plan({"direction": "neutral", "confidence": 0}, CFG)
        self.assertEqual(p["level"], "board")
        low = plan({"direction": "neutral", "confidence": 0}, CFG, board=True)
        self.assertEqual((low["level"], low["stop_atr"], low["target_atr"], low["max_trades"]), ("low", 1.0, 2.0, 1))

    def test_board_off_means_no_trades_on_neutral_days(self):
        cfg = load_config(None)
        cfg["board"]["enabled"] = False
        self.assertEqual(plan({"direction": "neutral", "confidence": 0}, cfg)["level"], "off")

    def test_validate_rejects_bad_appetite(self):
        cfg = load_config(None)
        cfg["appetite"]["low"]["stop_atr"] = 0
        self.assertTrue(validate(cfg))


class BoardTests(unittest.TestCase):
    def test_majority_enters(self):
        self.assertEqual(decide(votes(bear="hayır"))[0], "enter")

    def test_risk_veto(self):
        d, why = decide(votes(risk="hayır"))
        self.assertEqual(d, "shadow")
        self.assertIn("Risk", why)

    def test_minority_is_shadow(self):
        self.assertEqual(decide(votes(bull="hayır", bear="hayır"))[0], "shadow")

    def test_cannot_meet_is_shadow(self):
        def ask(*a):
            raise RuntimeError("limit")
        m = convene({"symbol": "XU030", "side": 1}, CFG, ask)
        self.assertEqual(m["decision"], "shadow")
        self.assertIn("toplanamadı", m["why"])

    def test_bad_answer_is_shadow(self):
        m = convene({"symbol": "XU030", "side": 1}, CFG, lambda *a: {"x": 1})
        self.assertEqual(m["decision"], "shadow")

    def test_meeting_has_votes(self):
        m = convene({"symbol": "XU030", "side": -1}, CFG, lambda *a: votes(bull="hayır"))
        self.assertEqual(m["decision"], "enter")
        self.assertEqual(m["votes"]["bull"]["vote"], "hayır")


class ClaudeCodeBoardTests(unittest.TestCase):
    def test_board_uses_claude_code_with_schema(self):
        import json
        from viop_bot.analyst import make_ask
        from viop_bot.board import SCHEMA
        seen = {}

        def runner(cmd, stdin, env, timeout):
            seen.update(cmd=cmd, stdin=stdin, env=env, timeout=timeout)
            return 0, json.dumps({"is_error": False, "structured_output": votes(bear="hayır")})
        cfg = load_config(None)
        cfg["analyst"]["claude_path"] = "claude"
        ask = make_ask(cfg, runner=runner, timeout=180)
        m = convene({"kontrat": "XU030", "sinyal": "alış"}, cfg, ask)
        self.assertEqual(m["decision"], "enter")
        self.assertIn(json.dumps(SCHEMA, ensure_ascii=False), seen["cmd"])
        self.assertNotIn("--bare", seen["cmd"])
        self.assertNotIn("ANTHROPIC_API_KEY", seen["env"])
        self.assertIn("XU030", seen["stdin"])
        self.assertEqual(seen["timeout"], 180)

    def test_no_claude_backend_means_no_ask(self):
        from viop_bot.analyst import make_ask
        cfg = load_config(None)
        cfg["analyst"]["backend"] = "none"
        self.assertIsNone(make_ask(cfg))


class RiskModeTests(unittest.TestCase):
    def ctx(self, **kw):
        now = dt.datetime(2026, 12, 21, 11, 0, tzinfo=IST)
        c = dict(symbol="XU030", side=1, now=now, bias={"direction": "neutral", "confidence": 0}, htf_ok=True,
                 day_card={"trades": 0, "net_tl": 0}, open_positions=[], events=[], contracts=1,
                 trade_enabled=True, mode="board", max_trades=1)
        c.update(kw)
        return c

    def test_board_mode_skips_morning_direction(self):
        self.assertEqual(check_entry(self.ctx(), CFG), (True, "GEÇER"))

    def test_board_mode_still_needs_higher_timeframes(self):
        self.assertFalse(check_entry(self.ctx(htf_ok=False), CFG)[0])

    def test_appetite_trade_limit(self):
        ok, why = check_entry(self.ctx(day_card={"trades": 1, "net_tl": 0}), CFG)
        self.assertFalse(ok)
        self.assertIn("iştah", why)

    def test_net_mode_unchanged(self):
        self.assertFalse(check_entry(self.ctx(mode="net"), CFG)[0])


class EngineBoardTests(unittest.TestCase):
    def make(self, direction, answer):
        cfg = load_config(None)
        cfg["higher_timeframes"] = []
        cfg["bias"]["require_daily_trend_agreement"] = False
        self.dir = tempfile.mkdtemp()
        self.clock = Clock(None)
        feed = FakeFeed({"XU030": BARS, "GOLD": BARS}, {"XU030": SPEC, "GOLD": SPEC}, now_fn=self.clock)
        state = State(self.dir)
        ledger = PaperLedger(os.path.join(self.dir, "ledger.json"), cfg["paper"])
        shadow = PaperLedger(os.path.join(self.dir, "shadow.json"), cfg["paper"])
        self.asked = []

        def ask(system, text, schema):
            self.asked.append(text)
            return answer
        eng = Engine(cfg, feed, state, ledger, analyst_client=analyst_client(direction), fetch=no_net,
                     rss_fetch=no_net, shadow=shadow, board_ask=ask)
        return eng, ledger, shadow, state

    def run_day(self, eng, day):
        t = dt.datetime(day.year, day.month, day.day, 8, 55, tzinfo=IST)
        while t <= t.replace(hour=18, minute=45):
            self.clock.t = t
            eng.tick(t)
            t += dt.timedelta(minutes=15)

    def signal_day(self):
        tr = [x for x in backtest(BARS, CFG, "tested")["trades"] if x["side"] > 0 and x["t"].hour <= 15]
        return tr[-1]["t"].date()

    def test_board_yes_opens_low_appetite_trade(self):
        day = self.signal_day()
        eng, ledger, shadow, state = self.make("neutral", votes())
        self.run_day(eng, day)
        self.assertEqual(len(self.asked), 1)
        self.assertIn("XU030", self.asked[0])
        self.assertEqual(len(ledger.positions), 1)
        p = ledger.positions[0]
        self.assertEqual((p["kind"], p["appetite"]), ("board", "low"))
        atr_stop = abs(p["entry"] - p["initial_stop"])
        atr_target = abs(p["target"] - p["entry"])
        self.assertAlmostEqual(atr_target / atr_stop, 2.0, delta=0.15)
        self.assertEqual(shadow.positions, [])
        snap = state.office_snapshot()
        self.assertEqual(snap["board"]["meetings"][-1]["decision"], "enter")
        self.assertEqual(snap["appetite"]["XU030"]["level"], "board")
        self.assertIn("Kurul", state.read("last_card", {})["text"])

    def test_board_no_goes_to_shadow_ledger(self):
        day = self.signal_day()
        eng, ledger, shadow, state = self.make("neutral", votes(risk="hayır"))
        self.run_day(eng, day)
        self.assertEqual(ledger.positions, [])
        self.assertEqual(len(shadow.positions), 1)
        self.assertEqual(shadow.positions[0]["status"], "closed")
        self.assertEqual(shadow.positions[0]["kind"], "shadow")
        text = state.read("last_card", {})["text"]
        self.assertIn("Gölge", text)
        ts = state.read("test_summary", {})
        self.assertEqual(ts["groups"]["shadow"]["trades"], 1)
        self.assertEqual(ts["groups"]["board"]["trades"], 0)

    def test_net_day_does_not_call_board(self):
        day = self.signal_day()
        eng, ledger, shadow, state = self.make("up", votes())
        self.run_day(eng, day)
        self.assertEqual(self.asked, [])
        self.assertEqual(ledger.positions[0]["kind"], "net")
        text = state.read("last_card", {})["text"]
        self.assertIn("Alış", text)
        self.assertEqual(state.read("test_summary", {})["groups"]["net"]["trades"], 1)


if __name__ == "__main__":
    unittest.main()
