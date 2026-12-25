import pytest

from app.services.accounts import hash_password
from tests.conftest import PASSWORD, SIGNUP_WIDGET, new_owner, new_widget


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/widgets"),
        ("POST", "/api/widgets"),
        ("GET", "/api/widgets/wgt_x"),
        ("PUT", "/api/widgets/wgt_x"),
        ("DELETE", "/api/widgets/wgt_x"),
        ("GET", "/api/widgets/wgt_x/snippet"),
    ],
)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}, {"Authorization": "Basic abc"}])
def test_requests_without_valid_auth_are_rejected(client, method, path, headers):
    response = client.request(method, path, headers=headers, json=SIGNUP_WIDGET)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_login_logout_and_wrong_password(client):
    new_owner(client)
    good = {"email": "OWNER@example.com", "password": PASSWORD}
    token = client.post("/api/auth/login", json=good).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/widgets", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/widgets", headers=headers).status_code == 401

    wrong_password = client.post("/api/auth/login", json={**good, "password": "not-the-password"})
    wrong_email = client.post("/api/auth/login", json={**good, "email": "nobody@example.com"})
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json() == wrong_email.json()


def test_password_hash_uses_the_full_cost_and_a_new_salt(monkeypatch):
    monkeypatch.undo()
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first.startswith("16384$") and first != second
    assert PASSWORD not in first


def test_expired_session_is_rejected(make_app):
    from fastapi.testclient import TestClient

    with TestClient(make_app(session_hours=0)) as client:
        assert client.get("/api/widgets", headers=new_owner(client)).status_code == 401


def test_duplicate_signup_conflicts(client):
    new_owner(client)
    body = {"name": "Again", "email": "Owner@Example.com", "password": PASSWORD}
    assert client.post("/api/auth/signup", json=body).status_code == 409


def test_widget_create_read_update_delete(client):
    headers = new_owner(client)
    widget = new_widget(client, headers)
    path = f"/api/widgets/{widget['id']}"

    assert client.get(path, headers=headers).json() == widget
    assert [w["id"] for w in client.get("/api/widgets", headers=headers).json()["widgets"]] == [widget["id"]]

    changed = client.put(path, headers=headers, json={**SIGNUP_WIDGET, "title": "New title"})
    assert changed.status_code == 200 and changed.json()["title"] == "New title"

    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404


def test_snippet_is_one_script_tag_for_this_widget(client):
    headers = new_owner(client)
    widget = new_widget(client, headers)
    expected = f'<script src="http://localhost:8000/widget.js?id={widget["id"]}"></script>'
    assert client.get(f"/api/widgets/{widget['id']}/snippet", headers=headers).json() == {"snippet": expected}


def test_tenant_b_cannot_see_or_change_tenant_a_widgets(client):
    a, b = new_owner(client, "a@example.com"), new_owner(client, "b@example.com")
    widget = new_widget(client, a)
    path = f"/api/widgets/{widget['id']}"

    assert client.get("/api/widgets", headers=b).json() == {"widgets": []}
    assert client.get(path, headers=b).status_code == 404
    assert client.get(f"{path}/snippet", headers=b).status_code == 404
    assert client.put(path, headers=b, json={**SIGNUP_WIDGET, "title": "hacked"}).status_code == 404
    assert client.delete(path, headers=b).status_code == 404
    assert client.get(path, headers=a).json() == widget


@pytest.mark.parametrize(
    "change, where",
    [
        ({"type": "carousel"}, "type"),
        ({"title": ""}, "title"),
        ({"title": "two\nlines"}, "title"),
        ({"title": "broken \ud800 unicode"}, "title"),
        ({"fields": []}, "fields"),
        ({"fields": [{"name": "a", "label": "A"}, {"name": "a", "label": "B"}]}, "fields"),
        ({"fields": [{"name": "fax_number", "label": "Fax"}]}, "fields"),
        ({"fields": [{"name": "Bad Name", "label": "A"}]}, "fields.0.name"),
        ({"display": {"color": "red; background: url(//evil)"}}, "display.color"),
        ({"tenant_id": "ten_other"}, "tenant_id"),
    ],
)
def test_bad_widget_is_rejected_with_the_field_named(client, change, where):
    import json

    body = json.dumps({**SIGNUP_WIDGET, **change})
    headers = {**new_owner(client), "Content-Type": "application/json"}
    response = client.post("/api/widgets", content=body, headers=headers)
    assert response.status_code == 422
    assert where in response.json()["error"]["fields"]


def test_broken_json_is_a_400(client):
    headers = {**new_owner(client), "Content-Type": "application/json"}
    response = client.post("/api/widgets", content="{oops", headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_json"
