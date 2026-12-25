import os
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.data.sqlite import SqliteDatabase
from app.main import create_app
from app.services import accounts

PASSWORD = "correct-horse-battery"

SIGNUP_WIDGET = {
    "type": "signup_form",
    "title": "Join the newsletter",
    "description": "One email a month.",
    "fields": [
        {"name": "email", "label": "Email", "type": "email", "required": True},
        {"name": "name", "label": "Name", "max_length": 50},
    ],
    "button_text": "Sign up",
}


@pytest.fixture(autouse=True)
def cheap_password_hashes(monkeypatch):
    """Nearly every test signs up an owner. test_owner_api checks the real cost once."""
    monkeypatch.setattr(accounts, "SCRYPT_COST", 2**4)


@pytest.fixture(autouse=True)
def no_waiting_for_the_disk(monkeypatch):
    """Skip the flush after every write. It only matters if the computer loses power mid-test."""
    normal_open = SqliteDatabase._open

    def quick_open(self):
        conn = normal_open(self)
        conn.execute("PRAGMA synchronous = OFF")
        return conn

    monkeypatch.setattr(SqliteDatabase, "_open", quick_open)


@pytest.fixture
def database(tmp_path):
    """Settings for an empty database: a SQLite file, or a new schema in TEST_DATABASE_URL."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        yield {"database_path": str(tmp_path / "test.db")}
        return
    import psycopg

    schema = f"test_{uuid.uuid4().hex}"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        yield {"database_url": f"{url}{'&' if '?' in url else '?'}options=-csearch_path%3D{schema}"}
        conn.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def make_app(database):
    apps = []

    def make(geo=lambda request: httpx.Response(503), **settings):
        """`geo` answers the geo lookups, so no test ever touches the network."""
        settings = Settings(**database, **settings)
        apps.append(create_app(settings, geo_transport=httpx.MockTransport(geo)))
        return apps[-1]

    yield make
    for app in apps:
        app.state.db.close()


@pytest.fixture
def client(make_app):
    with TestClient(make_app()) as client:
        yield client


def new_owner(client, email="owner@example.com") -> dict:
    """Sign up and return the auth headers."""
    response = client.post("/api/auth/signup", json={"name": "Owner", "email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def new_widget(client, headers, **changes) -> dict:
    response = client.post("/api/widgets", json={**SIGNUP_WIDGET, **changes}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()
