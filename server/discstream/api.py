"""Small HTTP API for the Kodi add-on (and for humans: GET / shows the status)."""
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config


def serve(svc):
    class H(BaseHTTPRequestHandler):
        def _json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/api/status"):
                return self._json(svc.status())
            if self.path in ("/", "/index.html"):
                st = svc.status()
                body = ("<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=2>"
                        "<title>discstream</title><body style='font-family:sans-serif;background:#111;color:#eee'>"
                        "<h2>discstream</h2><pre>%s</pre>" % html.escape(json.dumps(st, indent=2))).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                data = json.loads(self.rfile.read(n) or b"{}") if n else {}
            except ValueError:
                return self._json({"error": "bad json"}, 400)
            if self.path == "/api/player":
                svc.heartbeat(data)
                return self._json({"ok": True})
            if self.path == "/api/eject":
                return self._json({"ok": svc.eject()})
            self._json({"error": "not found"}, 404)

        def log_message(self, *a):
            pass

    ThreadingHTTPServer(("", config.API_PORT), H).serve_forever()
