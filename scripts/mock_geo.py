"""A stand-in for both geo providers, with a switch for each, so the fallback can be proven.

    curl -X POST http://localhost:9100/a/down     provider A answers 503
    curl -X POST http://localhost:9100/a/hang     provider A accepts the call and never answers in time
    curl -X POST http://localhost:9100/a/up       provider A works again       (same for /b/...)
    curl http://localhost:9100/                   shows both switches
"""
import json
import time
from http.server import BaseHTTPRequestHandler

from scripts.local_server import LocalServer

PORT = 9100
modes = {"a": "up", "b": "up"}

# The same answer shapes as the real services.
ANSWERS = {
    "a": {"status": "success", "country": "Pakistan", "countryCode": "PK", "city": "Mock City A"},
    "b": {"country_name": "Germany", "country_code": "DE", "city": "Mock City B"},
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        provider = self.path.strip("/").split("/")[0]
        if provider not in modes:
            return self.reply(200, modes)
        if modes[provider] == "hang":
            time.sleep(8)
        if modes[provider] != "up":
            return self.reply(503, {"error": True, "reason": "switched off"})
        self.reply(200, ANSWERS[provider])

    def do_POST(self):
        provider, _, mode = self.path.strip("/").partition("/")
        if provider not in modes or mode not in ("up", "down", "hang"):
            return self.reply(404, {"error": "use /a/up, /a/down, /a/hang, or the same with /b"})
        modes[provider] = mode
        self.reply(200, modes)

    def reply(self, status, body):
        data = json.dumps(body).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except ConnectionError:
            pass  # the caller stopped waiting, which is the point of "hang"

    def log_message(self, *_):
        pass


def make_server() -> LocalServer:
    return LocalServer(PORT, Handler)
