import json
import os
import tempfile
import unittest

from _load import ROOT  # noqa: F401  (puts the repo root on sys.path)

from viop_bot.config import DEFAULTS, load_config, validate


class Config(unittest.TestCase):
    def test_defaults_are_paper_and_not_live(self):
        cfg = load_config(None)
        self.assertEqual(cfg["execution"], "paper")
        self.assertIs(cfg["account"]["live_trading_enabled"], False)
        self.assertEqual(cfg["strategy"]["stop_atr"], 2.0)
        self.assertEqual(cfg["strategy"]["target_atr"], 4.0)
        self.assertEqual(cfg["paper"]["commission_per_side_pct"], 0.05)
        self.assertIs(cfg["contracts"]["GOLD"]["trade"], False)
        self.assertIs(cfg["contracts"]["XU030"]["trade"], True)

    def test_user_file_deep_merges(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "config.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"risk": {"max_contracts": 2}}, fh)
            cfg = load_config(p)
        self.assertEqual(cfg["risk"]["max_contracts"], 2)
        self.assertEqual(cfg["risk"]["risk_per_trade_tl"], 1000)
        self.assertEqual(DEFAULTS["risk"]["max_contracts"], 1)  # defaults not mutated

    def test_example_json_matches_defaults_keys(self):
        with open(os.path.join(ROOT, "viop_bot", "config.example.json"), encoding="utf-8") as fh:
            ex = json.load(fh)
        for k in DEFAULTS:
            self.assertIn(k, ex, k)

    def test_validate_rejects_bad_values(self):
        cfg = load_config(None)
        self.assertEqual(validate(cfg), [])
        cfg["strategy"]["stop_atr"] = 0
        cfg["session"]["flat_by"] = "16:00"
        problems = validate(cfg)
        self.assertEqual(len(problems), 2, problems)


if __name__ == "__main__":
    unittest.main()
