"""Local office page: http://127.0.0.1:8765 . Serves the page and /api/state, nothing else, on localhost only."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "office", "index.html")


def serve(state, host="127.0.0.1", port=8765, setup_fn=None, setup_status=None, page=PAGE):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path.split("?")[0] == "/api/state":
                snap = state.office_snapshot()
                snap["setup"] = setup_status() if setup_status else {}
                body = json.dumps(snap, ensure_ascii=False, default=str).encode("utf-8")
                return self._send(200, "application/json; charset=utf-8", body)
            if self.path in ("/", "/index.html"):
                with open(page, "rb") as fh:
                    return self._send(200, "text/html; charset=utf-8", fh.read())
            return self._send(404, "text/plain; charset=utf-8", b"yok")

        def do_POST(self):  # noqa: N802
            if self.path != "/api/setup" or not setup_fn:
                return self._send(404, "text/plain; charset=utf-8", b"yok")
            if self.headers.get("X-VIOP") != "1" or "json" not in (self.headers.get("Content-Type") or ""):
                return self._send(403, "text/plain; charset=utf-8", b"izin yok")
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 10000)
                data = json.loads(self.rfile.read(n).decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, "text/plain; charset=utf-8", b"hatali istek")
            setup_fn(data)
            return self._send(200, "application/json; charset=utf-8", b'{"ok": true}')

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
