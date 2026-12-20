import os
import re
import unittest

from _load import ROOT


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


class Docs(unittest.TestCase):
    def test_kurulum_covers_steps(self):
        k = read("viop_bot", "KURULUM.md")
        for w in ("Python", "MetaTrader 5", "GCM", "ANTHROPIC_API_KEY", "--check", "Görev Zamanlayıcı", "kâğıt",
                  "--fake", "--office", "TELEGRAM_BOT_TOKEN"):
            self.assertIn(w, k, w)

    def test_no_secrets_in_examples(self):
        for p in (("viop_bot", "config.example.json"), ("viop_bot", "KURULUM.md"), ("viop_bot", "baslat.bat")):
            t = read(*p)
            self.assertNotIn("sk-ant-", t, p)
            self.assertIsNone(re.search(r"[A-Za-z0-9_\-]{40,}", t), p)

    def test_requirements_and_launcher(self):
        r = read("viop_bot", "requirements.txt")
        self.assertIn("anthropic", r)
        self.assertIn('MetaTrader5; platform_system == "Windows"', r)
        self.assertIn("python -m viop_bot", read("viop_bot", "baslat.bat"))

    def test_readme_points_to_the_bot(self):
        self.assertIn("viop_bot/KURULUM.md", read("README.md"))


if __name__ == "__main__":
    unittest.main()
