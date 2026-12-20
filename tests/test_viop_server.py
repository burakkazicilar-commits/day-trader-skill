import json
import tempfile
import unittest
import urllib.error
import urllib.request

from _load import ROOT  # noqa: F401

from viop_bot.server import serve
from viop_bot.state import State


class Server(unittest.TestCase):
    def setUp(self):
        self.state = State(tempfile.mkdtemp())
        self.state.set_desk("news", "working", "Haberleri okuyorum")
        self.got = []
        self.srv = serve(self.state, port=0, setup_fn=lambda d: self.got.append(d),
                         setup_status=lambda: {"claude": False, "telegram": False})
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

    def post(self, data, header=True):
        req = urllib.request.Request(self.base + "/api/setup", data=json.dumps(data).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/json"},
                                                  **({"X-VIOP": "1"} if header else {})))
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_setup_needs_custom_header(self):
        self.assertEqual(self.post({"anthropic_key": "x"}, header=False), 403)
        self.assertEqual(self.got, [])

    def test_setup_post_calls_setup_fn(self):
        self.assertEqual(self.post({"anthropic_key": "x"}), 200)
        self.assertEqual(self.got, [{"anthropic_key": "x"}])

    def test_snapshot_reports_setup_status(self):
        _, _, body = self.get("/api/state")
        self.assertEqual(json.loads(body)["setup"], {"claude": False, "telegram": False})

    def test_binds_localhost_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
