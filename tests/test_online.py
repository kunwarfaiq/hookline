"""What changes when Hookline runs on a public server: other people's proxies, strangers, several
connections at once, and a database that should be left alone when there is nothing to do."""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.data import jobs
from scripts import seed
from tests.conftest import PASSWORD, new_owner, new_widget
from tests.test_submissions import stored, submit


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    return condition()


def test_visitor_ip_can_come_from_a_header_the_host_sets(make_app):
    client = TestClient(make_app(ip_burst=1, ip_per_second=0.001, client_ip_header="CF-Connecting-IP"))

    def send(address, forged):
        headers = {"CF-Connecting-IP": address, "X-Forwarded-For": forged}
        return client.post("/submissions", content=b"x", headers=headers).status_code

    assert send("203.0.113.5", "1.1.1.1") == 415
    assert send("203.0.113.5", "2.2.2.2") == 429  # X-Forwarded-For is not the header we were told to use
    assert send("203.0.113.6", "1.1.1.1") == 415


def test_signups_can_be_closed(make_app):
    client = TestClient(make_app(signups_open=False))
    response = client.post("/api/auth/signup", json={"name": "S", "email": "s@example.com", "password": PASSWORD})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_simultaneous_signups_with_one_email_make_one_account(make_app):
    client = TestClient(make_app())
    body = {"name": "S", "email": "Same@example.com", "password": PASSWORD}
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda _: client.post("/api/auth/signup", json=body).status_code, range(5)))
    assert sorted(codes) == [201, 409, 409, 409, 409]


@pytest.mark.parametrize("bad_id", ["%00", "wgt_%00", "%ED%A0%80", "WGT_X", "a" * 200])
def test_impossible_ids_are_a_404_and_never_reach_the_database(client, bad_id):
    headers = new_owner(client)
    assert client.get(f"/widgets/{bad_id}/config").status_code == 404
    assert client.get(f"/api/widgets/{bad_id}", headers=headers).status_code == 404
    assert client.get(f"/api/submissions/{bad_id}", headers=headers).status_code == 404
    assert client.get(f"/api/submissions?widget_id={bad_id}", headers=headers).status_code == 422
    assert client.get(f"/api/stats?widget_id={bad_id}", headers=headers).status_code == 422


def test_two_workers_cannot_take_the_same_job(make_app):
    """The second worker reaches for the job while the first is still in the middle of taking it."""
    app = make_app()
    client = TestClient(app)
    submit(client, new_widget(client, new_owner(client)))
    db = app.state.db

    def take():
        with db.write() as conn:
            return jobs.claim(conn)

    with ThreadPoolExecutor(1) as pool:
        with db.write() as conn:
            first = jobs.claim(conn)
            second = pool.submit(take)
            time.sleep(0.3)  # enough for the second one to find the job and start waiting for it
        assert first is not None
        assert second.result(timeout=10) is None


def test_worker_sleeps_until_there_is_work(make_app):
    app = make_app()
    looks, sent = [], []
    run_next = app.state.notifications.run_next
    app.state.notifications.run_next = lambda: (looks.append(1), run_next())[1]
    app.state.notifications.send = lambda *email: sent.append(email)

    with TestClient(app) as client:
        widget = new_widget(client, new_owner(client))
        assert wait_for(lambda: looks)
        time.sleep(1.2)
        assert len(looks) == 1  # nothing to do, so the database was asked once and then left alone
        submit(client, widget)
        assert wait_for(lambda: sent, seconds=3)


def test_worker_wakes_up_by_itself_for_a_retry(make_app):
    app = make_app(notify_retry_seconds=0.2)
    attempts = []

    def fail_once(*_):
        attempts.append(1)
        if len(attempts) == 1:
            raise TimeoutError("mail server is busy")

    app.state.notifications.send = fail_once
    with TestClient(app) as client:
        submit(client, new_widget(client, new_owner(client)))
        assert wait_for(lambda: len(attempts) == 2, seconds=5)


@pytest.fixture
def run_seed(monkeypatch, database):
    def run(*arguments, password="a-private-password"):
        monkeypatch.setenv("DEMO_PASSWORD", password)
        monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: Settings(**database)))
        monkeypatch.setattr(sys, "argv", ["seed", *arguments])
        seed.main()

    return run


def test_seeding_a_running_demo_again_keeps_its_leads(make_app, run_seed):
    run_seed("--if-missing")
    client = TestClient(make_app())
    login = {"email": "bakery@example.com", "password": "a-private-password"}
    owner = {"Authorization": f"Bearer {client.post('/api/auth/login', json=login).json()['token']}"}
    assert submit(client, {"id": "wgt_demo_signup"}, {"email": "real-visitor@example.com"}).status_code == 201
    before = stored(client, owner)

    run_seed("--if-missing")
    assert stored(client, owner) == before
    run_seed()
    assert client.post("/api/auth/login", json=login).status_code == 200
    assert client.get("/api/submissions", headers=owner).status_code == 401  # replaced, old sessions are gone


def test_public_demo_password_is_refused_for_a_real_database(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", seed.PUBLIC_PASSWORD)
    monkeypatch.setattr(Settings, "from_env", classmethod(lambda cls: Settings(database_url="postgresql://x")))
    monkeypatch.setattr(sys, "argv", ["seed"])
    with pytest.raises(SystemExit, match="DEMO_PASSWORD"):
        seed.main()


def test_secrets_are_not_shown_when_settings_are_printed():
    shown = repr(Settings(database_url="postgresql://user:hunter2@host/db", smtp_password="hunter3"))
    assert "hunter" not in shown
