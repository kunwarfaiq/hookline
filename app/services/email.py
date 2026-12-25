"""Ways to send an email. Each is a function: (to, subject, body) -> None, raising on failure."""
import logging
import smtplib
from collections.abc import Callable
from email.message import EmailMessage

log = logging.getLogger("hookline.email")
SendEmail = Callable[[str, str, str], None]


def to_console(to: str, subject: str, body: str) -> None:
    # The body holds a visitor's personal details, so it stays out of the log.
    log.info("email to %s: %s (%d characters)", to, subject, len(body))


def always_fails(to: str, subject: str, body: str) -> None:
    raise ConnectionError("EMAIL_MODE=fail: this mailer always breaks")


def over_smtp(host: str, port: int, sender: str, username: str = "", password: str = "") -> SendEmail:
    def send(to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = sender, to, subject
        message.set_content(body)
        with smtplib.SMTP(host, port, timeout=10) as server:
            if username:
                server.starttls()
                server.login(username, password)
            server.send_message(message)

    return send
