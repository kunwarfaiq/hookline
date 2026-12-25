import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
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


@pytest.fixture
def make_app(tmp_path):
    def make(geo=lambda request: httpx.Response(503), **settings):
        """`geo` answers the geo lookups, so no test ever touches the network."""
        settings = Settings(database_path=str(tmp_path / "test.db"), **settings)
        return create_app(settings, geo_transport=httpx.MockTransport(geo))

    return make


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
