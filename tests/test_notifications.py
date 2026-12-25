import time

import pytest
from fastapi.testclient import TestClient

from tests.conftest import new_owner, new_widget
from tests.test_submissions import stored, submit


class Setup:
    """An app whose worker only moves when the test says so (no `with`, so no background loop)."""

    def __init__(self, app):
        self.client = TestClient(app)
        self.owner = new_owner(self.client)
        self.widget = new_widget(self.client, self.owner)
        self.notifications = app.state.notifications
        self.db = app.state.db

    def jobs(self):
        with self.db.read() as conn:
            return [(row["status"], row["attempts"]) for row in conn.execute("SELECT * FROM jobs ORDER BY id")]


@pytest.fixture
def setup(make_app):
    return Setup(make_app(notify_max_attempts=3, notify_retry_seconds=0))


def test_owner_is_told_about_a_submission_once(setup):
    sent = []
    setup.notifications.send = lambda *email: sent.append(email)
    submit(setup.client, setup.widget, {"email": "ada@example.com"}, **{"Idempotency-Key": "same-key-1"})
    submit(setup.client, setup.widget, {"email": "ada@example.com"}, **{"Idempotency-Key": "same-key-1"})
    assert sent == []  # nothing is sent while the visitor waits

    while setup.notifications.run_next():
        pass
    [(to, subject, body)] = sent
    assert to == "owner@example.com"
    assert subject == "New submission: Join the newsletter"
    assert "Email: ada@example.com" in body
    assert setup.jobs() == [("done", 1)]


def test_broken_email_never_affects_the_submission_and_ends_in_an_alert(make_app, caplog):
    setup = Setup(make_app(email_mode="fail", notify_max_attempts=3, notify_retry_seconds=0))
    assert submit(setup.client, setup.widget).status_code == 201
    while setup.notifications.run_next():
        pass
    assert setup.jobs() == [("dead", 3)]
    assert "ALERT" in caplog.text
    assert len(stored(setup.client, setup.owner)) == 1


def test_email_that_recovers_is_delivered_on_a_retry(setup):
    attempts = []

    def flaky(*_):
        attempts.append(1)
        if len(attempts) < 3:
            raise TimeoutError("mail server is busy")

    setup.notifications.send = flaky
    submit(setup.client, setup.widget)
    while setup.notifications.run_next():
        pass
    assert setup.jobs() == [("done", 3)]


def test_retry_waits_for_its_delay(make_app):
    setup = Setup(make_app(email_mode="fail", notify_retry_seconds=60))
    submit(setup.client, setup.widget)
    assert setup.notifications.run_next() is True
    assert setup.notifications.run_next() is False
    assert setup.jobs() == [("pending", 1)]


def test_worker_runs_with_the_app_and_picks_up_interrupted_jobs(make_app):
    app = make_app()
    setup = Setup(app)
    submit(setup.client, setup.widget)
    with setup.db.write() as conn:
        conn.execute("UPDATE jobs SET status = 'running'")  # as if the server died while sending

    with TestClient(app):
        deadline = time.monotonic() + 10
        while setup.jobs()[0][0] != "done" and time.monotonic() < deadline:
            time.sleep(0.02)
    assert setup.jobs()[0][0] == "done"


def test_unknown_email_mode_stops_the_app_from_starting(make_app):
    with pytest.raises(ValueError, match="EMAIL_MODE"):
        make_app(email_mode="pigeon")
