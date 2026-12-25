import asyncio
import logging
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import new_owner, new_widget
from tests.test_submissions import stored, submit

A_ANSWER = {"status": "success", "country": "Pakistan", "countryCode": "PK", "city": "Lahore"}
B_ANSWER = {"country_name": "Germany", "country_code": "DE", "city": "Berlin"}
FROM_A = ("Pakistan", "PK", "Lahore", "ip-api.com")
FROM_B = ("Germany", "DE", "Berlin", "ipapi.co")
NO_GEO = (None, None, None, None)


def ok(answer):
    return lambda: httpx.Response(200, json=answer)


def down():
    raise httpx.ConnectError("provider is down")


def submit_with(make_app, a, b, ip="8.8.8.8", **settings):
    """Submit once with both providers played by functions. Returns the stored location and the calls."""
    calls = []

    def geo(request):
        name = "a" if request.url.host == "ip-api.com" else "b"
        calls.append(name)
        return (a if name == "a" else b)()

    app = make_app(geo=geo, **settings)
    owner = new_owner(TestClient(app))
    widget = new_widget(TestClient(app), owner)
    response = submit(TestClient(app, client=(ip, 5000)), widget)
    assert response.status_code == 201
    [row] = stored(TestClient(app), owner)
    return tuple(row[k] for k in ("country", "country_code", "city", "geo_provider")), calls


def test_provider_a_answers_and_b_is_not_called(make_app):
    assert submit_with(make_app, ok(A_ANSWER), ok(B_ANSWER)) == (FROM_A, ["a"])


@pytest.mark.parametrize(
    "broken_a",
    [
        down,
        lambda: httpx.Response(500),
        lambda: httpx.Response(429),
        lambda: httpx.Response(200, text="<html>not json"),
        ok({"status": "fail", "message": "reserved range"}),
        ok({"status": "success"}),
        ok(["not", "an", "object"]),
    ],
)
def test_provider_a_broken_in_any_way_means_b_answers(make_app, broken_a):
    assert submit_with(make_app, broken_a, ok(B_ANSWER)) == (FROM_B, ["a", "b"])


def test_both_providers_down_still_stores_the_submission(make_app):
    assert submit_with(make_app, down, down) == (NO_GEO, ["a", "b"])


def test_hanging_provider_is_cut_off(make_app):
    async def hang(request):
        if request.url.host == "ip-api.com":
            await asyncio.sleep(30)
        return httpx.Response(200, json=B_ANSWER)

    app = make_app(geo=hang, geo_timeout_seconds=0.2)
    owner = new_owner(TestClient(app))
    widget = new_widget(TestClient(app), owner)
    started = time.monotonic()
    assert submit(TestClient(app, client=("8.8.8.8", 5000)), widget).status_code == 201
    assert time.monotonic() - started < 5
    assert stored(TestClient(app), owner)[0]["geo_provider"] == "ipapi.co"


def test_private_addresses_are_not_sent_to_the_providers(make_app):
    assert submit_with(make_app, ok(A_ANSWER), ok(B_ANSWER), ip="192.168.1.10") == (NO_GEO, [])


def test_visitor_ip_is_never_logged(make_app, caplog):
    caplog.set_level(logging.INFO)
    submit_with(make_app, down, down)
    assert "trying the next one" in caplog.text
    assert "8.8.8.8" not in caplog.text
