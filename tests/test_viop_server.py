import json
import tempfile
import unittest
import urllib.request

from _load import ROOT  # noqa: F401

from viop_bot.server import serve
from viop_bot.state import State


class Server(unittest.TestCase):
    def setUp(self):
        self.state = State(tempfile.mkdtemp())
        self.state.set_desk("news", "working", "Haberleri okuyorum")
        self.srv = serve(self.state, port=0)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.status, r.headers, r.read().decode("utf-8")

    def test_api_state_returns_snapshot(self):
        status, headers, body = self.get("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        data = json.loads(body)
        for k in ("desks", "day_card", "bias"):
            self.assertIn(k, data)
        self.assertEqual(data["desks"]["news"]["status"], "working")

    def test_index_served(self):
        status, _, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("Trade ofisi", body)
        self.assertIn("/api/state", body)

    def test_binds_localhost_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
