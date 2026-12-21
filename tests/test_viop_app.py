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


class Entry(unittest.TestCase):
    def test_smoke_env_runs_one_tick_without_browser(self):
        seen, opened = [], []
        d = tempfile.mkdtemp()
        rc = app.run_app([], main_fn=lambda a: seen.append(a) or 0, base_dir=d,
                         open_browser=lambda u: opened.append(u), env={"VIOP_SMOKE": "1"})
        self.assertEqual((rc, seen, opened), (0, [["--office", "--once"]], []))

    def test_crash_is_shown_and_logged_not_closed(self):
        d = tempfile.mkdtemp()
        waited, out = [], []
        def boom(**kw):
            raise RuntimeError("port 8765 kullanımda")
        rc = app.entry(run=boom, base_dir=d, input_fn=lambda p="": waited.append(p), out=out.append)
        self.assertEqual(rc, 1)
        self.assertEqual(len(waited), 1)
        with open(os.path.join(d, "trader", "hata.log"), encoding="utf-8") as fh:
            self.assertIn("port 8765", fh.read())
        self.assertTrue(any("hata.log" in o for o in out))

    def test_nonzero_exit_waits_for_enter(self):
        waited = []
        rc = app.entry(run=lambda **kw: 2, base_dir=tempfile.mkdtemp(), input_fn=lambda p="": waited.append(p),
                       out=lambda *a: None)
        self.assertEqual((rc, len(waited)), (2, 1))
