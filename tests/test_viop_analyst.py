import datetime as dt
import json
import types
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.analyst import analyze
from viop_bot.bars import IST
from viop_bot.bias import final_bias, render_morning_report
from viop_bot.config import load_config

CTX = {"_overnight": {"es_pct": 0.6, "usdtry_pct": 0.1, "gold_pct": -0.2},
       "XU030": {"daily_trend": 1, "prev_close": 13900.0}, "GOLD": {"daily_trend": -1}, "USD": {"daily_trend": 1}}


class FakeClient:
    def __init__(self, payload=None, raise_exc=None, stop_reason="end_turn"):
        self.calls = []
        outer = self

        class Messages:
            def create(self, **kw):
                outer.calls.append(kw)
                if raise_exc:
                    raise raise_exc
                text = payload if isinstance(payload, str) else json.dumps(payload)
                return types.SimpleNamespace(stop_reason=stop_reason, model=kw["model"],
                                             content=[types.SimpleNamespace(type="text", text=text)])

        self.beta = types.SimpleNamespace(messages=Messages())


def good():
    one = lambda d, c: {"direction": d, "confidence": c, "reasons": ["gerekçe"], "risk_times": []}  # noqa: E731
    return {"summary": "özet", "XU030": one("up", 80), "GOLD": one("neutral", 30), "USD": one("down", 60)}


class Analyst(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None)
        self.cfg["analyst"]["fallback"] = "none"   # these tests pin the no-fallback behaviour

    def test_analyst_parses_valid_response(self):
        fc = FakeClient(good())
        a = analyze(CTX, [], [{"title": "x", "summary": "y"}], self.cfg, client=fc)
        self.assertEqual(a["XU030"]["direction"], "up")
        self.assertEqual(a["USD"]["confidence"], 60)
        self.assertTrue(a["_meta"]["ok"])
        kw = fc.calls[0]
        self.assertEqual(kw["model"], "claude-opus-5-5")
        self.assertEqual(kw["output_config"]["format"]["type"], "json_schema")

    def test_analyst_bad_json_is_neutral(self):
        a = analyze(CTX, [], [], self.cfg, client=FakeClient("bu json değil"))
        self.assertFalse(a["_meta"]["ok"])
        for k in ("XU030", "GOLD", "USD"):
            self.assertEqual((a[k]["direction"], a[k]["confidence"]), ("neutral", 0))

    def test_analyst_schema_violation_is_neutral(self):
        bad = good()
        bad["XU030"]["direction"] = "sideways"
        self.assertEqual(analyze(CTX, [], [], self.cfg, client=FakeClient(bad))["XU030"]["direction"], "neutral")

    def test_analyst_refusal_is_neutral(self):
        a = analyze(CTX, [], [], self.cfg, client=FakeClient(good(), stop_reason="refusal"))
        self.assertFalse(a["_meta"]["ok"])

    def test_analyst_exception_is_neutral(self):
        a = analyze(CTX, [], [], self.cfg, client=FakeClient(raise_exc=TimeoutError("yavaş")))
        self.assertFalse(a["_meta"]["ok"])
        self.assertEqual(a["XU030"]["direction"], "neutral")

    def test_bias_requires_daily_trend_agreement(self):
        def an(d, c):
            return {"XU030": {"direction": d, "confidence": c, "reasons": [], "risk_times": []}, "_meta": {"ok": True}}
        down_ctx = {"XU030": {"daily_trend": -1}}
        up_ctx = {"XU030": {"daily_trend": 1}}
        self.assertEqual(final_bias(an("up", 80), down_ctx, self.cfg)["XU030"]["direction"], "neutral")
        self.assertEqual(final_bias(an("up", 80), up_ctx, self.cfg)["XU030"]["direction"], "up")
        self.assertEqual(final_bias(an("up", 40), up_ctx, self.cfg)["XU030"]["direction"], "neutral")

    def test_morning_report_mentions_events(self):
        a = analyze(CTX, [], [], self.cfg, client=FakeClient(good()))
        b = final_bias(a, CTX, self.cfg)
        ev = [{"time": dt.datetime(2027, 1, 21, 14, 0, tzinfo=IST), "name": "TCMB PPK faiz kararı", "importance": "high"}]
        txt = render_morning_report(b, a, ev, dt.date(2027, 1, 21), self.cfg)
        self.assertIn("TCMB", txt)
        self.assertIn("XU030", txt)
        self.assertIn("SABAH RAPORU", txt)


if __name__ == "__main__":
    unittest.main()
