"""A small local web server, used for the mock geo providers and the customer test page."""
import socketserver
import threading
from http.server import ThreadingHTTPServer


class LocalServer(ThreadingHTTPServer):
    def __init__(self, port: int, handler):
        super().__init__(("127.0.0.1", port), handler)

    def server_bind(self):
        # The standard version also looks up this computer's full network name. That can take
        # seconds, and crashes on Windows if the name has characters outside UTF-8.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def start_in_background(self) -> None:
        threading.Thread(target=self.serve_forever, daemon=True).start()
