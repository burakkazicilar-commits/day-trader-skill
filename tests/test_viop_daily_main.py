import contextlib
import io
import json
import os
import tempfile
import unittest

import _load  # noqa: F401

from viop_bot.main import main


class DailyMain(unittest.TestCase):
    def test_demo_replay_trades_and_prints_a_card(self):
        d, out = tempfile.mkdtemp(), io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--fake", "--state", d, "--speed", "0"]), 0)
        self.assertIn("GÜN SONU KARTI", out.getvalue())
        with open(os.path.join(d, "portfoy-demo", "book.json"), encoding="utf-8") as fh:
            book = json.load(fh)
        self.assertGreater(len(book["closed"]), 5)
        self.assertEqual({c["rule"] for c in book["closed"]}, {"turtle", "ibs"})
        for c in book["closed"]:
            self.assertGreater(c["pnl_tl"], -1.5 * c["risk_tl"])

    def test_demo_restarts_from_day_one(self):
        d = tempfile.mkdtemp()
        cards = []
        for _ in range(2):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(["--fake", "--state", d, "--speed", "0"])
            cards.append(out.getvalue())
        self.assertEqual(cards[0], cards[1])


if __name__ == "__main__":
    unittest.main()
