import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import new_owner, new_widget

SITE = "http://customer.example"
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def owner(client):
    return new_owner(client)


@pytest.fixture
def widget(client, owner):
    return new_widget(client, owner)


def submit(client, widget, fields=None, **headers):
    body = {"widget_id": widget["id"], "fields": {"email": "ada@example.com"} if fields is None else fields}
    return client.post("/submissions", json=body, headers={"Origin": SITE, **headers})


def stored(client, owner) -> list[dict]:
    return client.get("/api/submissions", headers=owner).json()["submissions"]


def test_valid_cross_origin_submission_is_stored_for_the_right_widget_and_tenant(client, owner, widget):
    other_owner = new_owner(client, "other@example.com")
    response = submit(client, widget, {"email": " ada@example.com ", "name": "Ada"})

    assert response.status_code == 201
    assert response.headers["access-control-allow-origin"] == "*"
    [row] = stored(client, owner)
    assert row["id"] == response.json()["id"]
    assert row["widget_id"] == widget["id"]
    assert row["data"] == {"email": "ada@example.com", "name": "Ada"}
    assert row["origin"] == SITE

    assert stored(client, other_owner) == []
    assert client.get(f"/api/submissions/{row['id']}", headers=owner).status_code == 200
    assert client.get(f"/api/submissions/{row['id']}", headers=other_owner).status_code == 404


def test_preflight_is_answered(client):
    response = client.options(
        "/submissions",
        headers={
            "Origin": SITE,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,idempotency-key",
        },
    )
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == "*"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert response.headers["access-control-allow-headers"] == "Content-Type, Idempotency-Key"


def test_owner_api_gives_other_websites_no_cors_access(client, owner):
    response = client.get("/api/widgets", headers={**owner, "Origin": SITE})
    assert "access-control-allow-origin" not in response.headers
    preflight = client.options("/api/widgets", headers={"Origin": SITE, "Access-Control-Request-Method": "GET"})
    assert preflight.status_code == 405
    assert "access-control-allow-origin" not in preflight.headers


@pytest.mark.parametrize(
    "fields, where",
    [
        ({}, "email"),
        ({"email": "not-an-email"}, "email"),
        ({"email": "a@b.co", "name": "x" * 51}, "name"),
        ({"email": "a@b.co", "name": "line\nbreak"}, "name"),
        ({"email": "a@b.co", "is_admin": "true"}, "is_admin"),
    ],
)
def test_invalid_answers_get_a_message_per_field(client, owner, widget, fields, where):
    response = submit(client, widget, fields)
    assert response.status_code == 422
    assert where in response.json()["error"]["fields"]
    assert stored(client, owner) == []


@pytest.mark.parametrize(
    "body, status",
    [
        (b"", 400),
        (b"{oops", 400),
        (b"\xff\xfe\x00", 400),
        (b"[" * 10_000, 400),  # deep nesting makes the JSON parser hit its recursion limit
        (b"1" * 5_000, 400),  # longer than Python will turn into an int
        (b"null", 422),
        (b"[]", 422),
        (b'{"widget_id": 5, "fields": {}}', 422),
        (b'{"widget_id": "WIDGET", "fields": "text"}', 422),
        (b'{"widget_id": "WIDGET", "fields": {"email": NaN}}', 422),
        (b'{"widget_id": "WIDGET", "fields": {"email": {"$ne": ""}}}', 422),
        (b'{"widget_id": "WIDGET", "fields": {"email": "a@b.co", "name": "\\ud800"}}', 422),
        (b'{"widget_id": "WIDGET", "fields": {"email": "a@b.co", "\\ud800": "x"}}', 422),
        (b'{"widget_id": "WIDGET", "fields": {"email": "a@b.co", "name": "\\u0000"}}', 422),
        (b'{"widget_id": "WIDGET", "fields": {"email": "a@b.co"}, "tenant_id": "x"}', 422),
        (b'{"widget_id": "wgt_missing", "fields": {"email": "a@b.co"}}', 404),
    ],
)
def test_malformed_payload_is_a_clean_4xx_never_a_500(client, owner, widget, body, status):
    response = client.post("/submissions", content=body.replace(b"WIDGET", widget["id"].encode()), headers=JSON)
    assert response.status_code == status, response.text
    assert set(response.json()["error"]) >= {"code", "message"}
    assert response.headers["access-control-allow-origin"] == "*"
    assert stored(client, owner) == []


def test_oversized_payload_is_413_with_or_without_a_declared_length(client, widget):
    big = json.dumps({"widget_id": widget["id"], "fields": {"email": "x" * 20_000}}).encode()
    declared = client.post("/submissions", content=big, headers=JSON)
    chunked = client.post("/submissions", content=iter([big[:9_000], big[9_000:]]), headers=JSON)
    for response in (declared, chunked):
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "too_large"
        assert response.headers["access-control-allow-origin"] == "*"


def test_other_content_types_are_415(client, widget):
    response = client.post("/submissions", content=b"{}", headers={"Content-Type": "text/plain"})
    assert response.status_code == 415


def test_retry_with_the_same_key_is_stored_once(client, owner, widget):
    first = submit(client, widget, **{"Idempotency-Key": "retry-0001"})
    again = submit(client, widget, **{"Idempotency-Key": "retry-0001"})
    changed = submit(client, widget, {"email": "eve@example.com"}, **{"Idempotency-Key": "retry-0001"})
    assert (first.status_code, again.status_code, changed.status_code) == (201, 200, 409)
    assert first.json() == again.json()
    assert len(stored(client, owner)) == 1


def test_simultaneous_retries_are_stored_once(client, owner, widget):
    with ThreadPoolExecutor(5) as pool:
        replies = list(pool.map(lambda _: submit(client, widget, **{"Idempotency-Key": "race-00001"}), range(5)))
    assert sorted(r.status_code for r in replies) == [200, 200, 200, 200, 201]
    assert len(stored(client, owner)) == 1


def test_bad_idempotency_key_is_rejected(client, widget):
    assert submit(client, widget, **{"Idempotency-Key": "short"}).status_code == 422


def test_unexpected_crash_is_a_json_500_the_browser_can_read(client, widget, monkeypatch):
    def crash(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(client.app.state.submissions, "_store", crash)
    response = submit(client, widget)
    assert response.status_code == 500
    assert "secret" not in response.text
    assert response.headers["access-control-allow-origin"] == "*"


def test_widget_deleted_while_a_submission_is_in_progress_is_a_404(make_app):
    def delete_widget_during_geo_lookup(request):
        client.delete(f"/api/widgets/{widget['id']}", headers=owner)
        return httpx.Response(503)

    client = TestClient(make_app(geo=delete_widget_during_geo_lookup, geo_local_test_ip="8.8.8.8"))
    owner = new_owner(client)
    widget = new_widget(client, owner)
    assert submit(client, widget).status_code == 404
