"""Local office page: http://127.0.0.1:8765 . Serves the page and /api/state, nothing else, on localhost only."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "office", "index.html")


def serve(state, host="127.0.0.1", port=8765):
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
                body = json.dumps(state.office_snapshot(), ensure_ascii=False, default=str).encode("utf-8")
                return self._send(200, "application/json; charset=utf-8", body)
            if self.path in ("/", "/index.html"):
                with open(PAGE, "rb") as fh:
                    return self._send(200, "text/html; charset=utf-8", fh.read())
            return self._send(404, "text/plain; charset=utf-8", b"yok")

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
