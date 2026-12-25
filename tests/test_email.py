import email
import socketserver
import threading

import pytest

from app.services.email import over_smtp


class FakeMailServer(socketserver.StreamRequestHandler):
    """Just enough SMTP to accept one message."""

    def handle(self):
        self.wfile.write(b"220 test\r\n")
        while line := self.rfile.readline():
            command = line[:4].upper()
            if command == b"DATA":
                self.wfile.write(b"354 go on\r\n")
                lines = []
                while (part := self.rfile.readline()) != b".\r\n":
                    lines.append(part)
                self.server.received.append(b"".join(lines))
            self.wfile.write(b"221 bye\r\n" if command == b"QUIT" else b"250 ok\r\n")
            if command == b"QUIT":
                return


def test_smtp_mode_delivers_a_real_message():
    with socketserver.TCPServer(("127.0.0.1", 0), FakeMailServer) as server:
        server.received = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        send = over_smtp("127.0.0.1", server.server_address[1], "hookline@localhost")
        send("owner@example.com", "New submission: Café", "Name: Zoë")
        server.shutdown()
    message = email.message_from_bytes(server.received[0], policy=email.policy.default)
    assert (message["To"], message["Subject"]) == ("owner@example.com", "New submission: Café")
    assert message.get_content().strip() == "Name: Zoë"


def test_smtp_mode_raises_when_no_server_is_there():
    with pytest.raises(OSError):
        over_smtp("127.0.0.1", 1, "a@b.co")("owner@example.com", "s", "b")
