import builtins
import contextlib
import io
import unittest
from unittest import mock

import _load  # noqa: F401

from viop_bot.config import DEFAULTS
from viop_bot.feeds import FeedUnavailable, MT5Feed


class MT5Messages(unittest.TestCase):
    def test_missing_dependency_is_named(self):
        real = builtins.__import__

        def fake(name, *a, **k):
            if name == "MetaTrader5":
                raise ModuleNotFoundError("No module named 'numpy'", name="numpy")
            return real(name, *a, **k)

        with mock.patch("builtins.__import__", fake):
            with self.assertRaises(FeedUnavailable) as cm:
                MT5Feed(DEFAULTS)
        self.assertIn("numpy", str(cm.exception))

    def test_terminal_not_running_explains_what_to_do(self):
        mt5 = mock.Mock()
        mt5.initialize.return_value = False
        mt5.last_error.return_value = (-10003, "IPC initialize failed")
        with mock.patch.dict("sys.modules", {"MetaTrader5": mt5}):
            with self.assertRaises(FeedUnavailable) as cm:
                MT5Feed(DEFAULTS)
        self.assertIn("MetaTrader 5 programı", str(cm.exception))

    def test_offset_hint_only_for_mt5(self):
        from viop_bot.main import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["--mode", "viop", "--fake", "--check"]), 0)
        self.assertNotIn("server_utc_offset_hours", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
