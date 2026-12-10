"""Local web UI (stdlib http.server only, no external assets)."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .core import BlastRadius, BlastRadiusError

INDEX = Path(__file__).resolve().parent / "static" / "index.html"


def make_handler(app: BlastRadius):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep demo output clean
            pass

        def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj: object, status: int = 200) -> None:
            self._send(json.dumps(obj).encode(), "application/json", status)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            try:
                if parsed.path in ("/", "/index.html"):
                    self._send(INDEX.read_bytes(), "text/html; charset=utf-8")
                elif parsed.path == "/api/graph":
                    self._json(app.graph())
                elif parsed.path == "/api/analyze":
                    self._json(app.analyze(params.get("node", ""),
                                           params.get("severity", "sev1")))
                elif parsed.path == "/api/path":
                    self._json(app.dependency_path(params.get("from", ""),
                                                   params.get("to", "")))
                elif parsed.path == "/api/spof":
                    self._json(app.single_points_of_failure())
                else:
                    self._json({"error": "not found"}, 404)
            except BlastRadiusError as exc:
                self._json({"error": str(exc)}, 400)

    return Handler


def serve(app: BlastRadius, host: str = "127.0.0.1", port: int = 8765) -> None:
    # Relate connections are thread-affine (threadsafety=1), so serve serially.
    server = HTTPServer((host, port), make_handler(app))
    print(f"Blast Radius UI: http://{host}:{port}  (synthetic demo data, Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
