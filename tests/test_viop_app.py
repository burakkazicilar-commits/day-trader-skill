import json
import os
import tempfile
import unittest

from _load import ROOT  # noqa: F401

from viop_bot import app


class App(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.saved = []

    def setup(self, answers, env=None):
        it = iter(answers)
        env = {} if env is None else env
        app.first_run_setup(self.d, input_fn=lambda prompt="": next(it), env=env,
                            save_env=lambda k, v: self.saved.append((k, v)), out=lambda *a: None)
        return env

    def test_creates_config_from_example(self):
        self.setup(["", "h"])
        with open(os.path.join(self.d, "trader", "config.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        self.assertEqual(cfg["execution"], "paper")

    def test_saves_claude_key_to_user_environment_not_file(self):
        env = self.setup(["sk-test-123", "h"])
        self.assertIn(("ANTHROPIC_API_KEY", "sk-test-123"), self.saved)
        self.assertEqual(env["ANTHROPIC_API_KEY"], "sk-test-123")
        for root, _, files in os.walk(self.d):
            for f in files:
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    self.assertNotIn("sk-test-123", fh.read(), f)

    def test_telegram_answers_enable_it(self):
        env = self.setup(["", "e", "123:abc", "42"])
        self.assertEqual(env["TELEGRAM_BOT_TOKEN"], "123:abc")
        with open(os.path.join(self.d, "trader", "config.json"), encoding="utf-8") as fh:
            self.assertTrue(json.load(fh)["telegram"]["enabled"])

    def test_second_run_asks_nothing(self):
        self.setup(["", "h"])
        app.first_run_setup(self.d, input_fn=lambda p="": self.fail("asked again"), env={}, save_env=None,
                            out=lambda *a: None)

    def test_existing_key_is_not_asked(self):
        self.setup(["h"], env={"ANTHROPIC_API_KEY": "x"})
        self.assertEqual([k for k, _ in self.saved], [])

    def test_args_are_passed_to_main(self):
        seen = []
        rc = app.run_app(["--check"], main_fn=lambda a: seen.append(a) or 0, base_dir=self.d, open_browser=None)
        self.assertEqual((rc, seen), (0, [["--check"]]))


if __name__ == "__main__":
    unittest.main()
