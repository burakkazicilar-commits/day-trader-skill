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

    def test_double_click_asks_nothing_and_opens_office(self):
        seen, opened = [], []
        def no_input(*a):
            raise AssertionError("console question asked")
        rc = app.run_app([], main_fn=lambda a: seen.append(a) or 0, base_dir=self.d,
                         open_browser=lambda url: opened.append(url), input_fn=no_input)
        self.assertEqual((rc, seen, opened), (0, [["--office"]], ["http://127.0.0.1:8765"]))
        self.assertTrue(os.path.exists(os.path.join(self.d, "trader", "config.json")))

    def test_apply_setup_sets_env_and_telegram(self):
        env, saved = {}, []
        cfgp = app.ensure_config(self.d)
        app.apply_setup({"anthropic_key": " k1 ", "telegram_token": "t", "telegram_chat": "9"}, cfgp, env=env,
                        save_env=lambda k, v: saved.append(k))
        self.assertEqual(env["ANTHROPIC_API_KEY"], "k1")
        self.assertEqual(sorted(saved), ["ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"])
        with open(cfgp, encoding="utf-8") as fh:
            self.assertTrue(json.load(fh)["telegram"]["enabled"])
        with open(cfgp, encoding="utf-8") as fh:
            self.assertNotIn("k1", fh.read())

    def test_args_are_passed_to_main(self):
        seen = []
        rc = app.run_app(["--check"], main_fn=lambda a: seen.append(a) or 0, base_dir=self.d, open_browser=None)
        self.assertEqual((rc, seen), (0, [["--check"]]))


if __name__ == "__main__":
    unittest.main()
