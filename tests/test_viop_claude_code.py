import json
import unittest

from _load import ROOT  # noqa: F401

from viop_bot.analyst import analyze
from viop_bot.bias import final_bias, render_morning_report
from viop_bot.config import load_config

CTX = {"_overnight": {}, "XU030": {"daily_trend": 1}, "GOLD": {"daily_trend": -1}, "USD": {}}


def good():
    one = lambda d, c: {"direction": d, "confidence": c, "reasons": ["r"], "risk_times": []}  # noqa: E731
    return {"summary": "özet", "XU030": one("up", 80), "GOLD": one("neutral", 20), "USD": one("neutral", 0)}


class Runner:
    def __init__(self, stdout, returncode=0):
        self.stdout, self.returncode, self.calls = stdout, returncode, []

    def __call__(self, cmd, stdin, env, timeout):
        self.calls.append((cmd, stdin, env))
        return self.returncode, self.stdout


def cfg_cc():
    cfg = load_config(None)
    cfg["analyst"]["backend"] = "claude_code"
    cfg["analyst"]["claude_path"] = "claude"
    return cfg


class ClaudeCode(unittest.TestCase):
    def test_default_backend_is_claude_code_with_technical_fallback(self):
        a = load_config(None)["analyst"]
        self.assertEqual((a["backend"], a["fallback"]), ("claude_code", "technical"))

    def test_structured_output_is_used(self):
        r = Runner(json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": good()}))
        a = analyze(CTX, [], [{"title": "t", "summary": "s"}], cfg_cc(), runner=r)
        self.assertTrue(a["_meta"]["ok"])
        self.assertEqual(a["_meta"]["backend"], "claude_code")
        self.assertEqual(a["XU030"]["direction"], "up")
        cmd, stdin, env = r.calls[0]
        self.assertEqual(cmd[:2], ["claude", "-p"])
        self.assertIn("--json-schema", cmd)
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "json")
        self.assertNotIn("--bare", cmd)
        self.assertIn("Piyasa durumu", stdin)

    def test_api_key_is_hidden_so_the_subscription_is_used(self):
        import os
        r = Runner(json.dumps({"is_error": False, "structured_output": good()}))
        old = dict(os.environ)
        os.environ["ANTHROPIC_API_KEY"] = "sk-x"
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "y"
        try:
            analyze(CTX, [], [], cfg_cc(), runner=r)
        finally:
            os.environ.clear()
            os.environ.update(old)
        env = r.calls[0][2]
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", env)

    def test_result_text_json_is_accepted(self):
        r = Runner(json.dumps({"is_error": False, "result": "```json\n%s\n```" % json.dumps(good())}))
        self.assertEqual(analyze(CTX, [], [], cfg_cc(), runner=r)["XU030"]["direction"], "up")

    def test_error_falls_back_to_daily_trend(self):
        r = Runner(json.dumps({"is_error": True, "result": "usage limit reached"}))
        a = analyze(CTX, [], [], cfg_cc(), runner=r)
        self.assertFalse(a["_meta"]["ok"])
        self.assertTrue(a["_meta"]["fallback"])
        self.assertIn("usage limit", a["_meta"]["error"])
        b = final_bias(a, CTX, load_config(None))
        self.assertEqual((b["XU030"]["direction"], b["GOLD"]["direction"], b["USD"]["direction"]), ("up", "down", "neutral"))
        txt = render_morning_report(b, a, [], __import__("datetime").date(2026, 12, 21), load_config(None))
        self.assertIn("günlük trend", txt)

    def test_missing_claude_falls_back(self):
        def runner(*a, **k):
            raise FileNotFoundError("claude")
        a = analyze(CTX, [], [], cfg_cc(), runner=runner)
        self.assertTrue(a["_meta"]["fallback"])

    def test_fallback_off_means_neutral(self):
        cfg = cfg_cc()
        cfg["analyst"]["fallback"] = "none"
        a = analyze(CTX, [], [], cfg, runner=Runner("not json", 1))
        self.assertEqual(a["XU030"]["direction"], "neutral")

    def test_backend_none_uses_daily_trend(self):
        cfg = load_config(None)
        cfg["analyst"]["backend"] = "none"
        a = analyze(CTX, [], [], cfg)
        self.assertEqual(final_bias(a, CTX, cfg)["XU030"]["direction"], "up")


if __name__ == "__main__":
    unittest.main()
