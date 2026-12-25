"""Serves customer-site/ on its own port. A different port is a different origin, so to the browser
this is somebody else's website and every rule about cross-origin requests applies."""
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from scripts.local_server import LocalServer

PORT = 5500
FOLDER = Path(__file__).resolve().parent.parent / "customer-site"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def make_server() -> LocalServer:
    return LocalServer(PORT, partial(QuietHandler, directory=str(FOLDER)))
