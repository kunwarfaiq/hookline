import re

import pytest

from tests.conftest import SIGNUP_WIDGET, new_owner, new_widget

SITE = {"Origin": "http://customer.example"}


@pytest.fixture
def owner(client):
    return new_owner(client)


@pytest.fixture
def widget(client, owner):
    return new_widget(client, owner)


def bundle_path(client) -> str:
    return re.search(r"/assets/widget\.[0-9a-f]{10}\.js", client.get("/widget.js?id=x").text)[0]


def test_config_is_small_cached_and_open_to_any_site(client, widget):
    response = client.get(f"/widgets/{widget['id']}/config", headers=SITE)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=60"
    assert response.headers["access-control-allow-origin"] == "*"
    assert len(response.content) < 1024


def test_config_says_nothing_about_the_owner(client, widget):
    config = client.get(f"/widgets/{widget['id']}/config").json()
    assert set(config) == {"id", "type", "title", "description", "fields", "button_text", "display", "honeypot"}


def test_unchanged_config_is_a_304_and_an_edit_is_not(client, owner, widget):
    path = f"/widgets/{widget['id']}/config"
    etag = client.get(path).headers["etag"]
    same = client.get(path, headers={"If-None-Match": etag})
    assert (same.status_code, same.content) == (304, b"")
    assert same.headers["cache-control"] == "public, max-age=60"

    client.put(f"/api/widgets/{widget['id']}", headers=owner, json={**SIGNUP_WIDGET, "title": "New"})
    edited = client.get(path, headers={"If-None-Match": etag})
    assert edited.status_code == 200 and edited.json()["title"] == "New"


def test_unknown_widget_config_is_a_404_the_browser_can_read(client):
    response = client.get("/widgets/wgt_nope/config", headers=SITE)
    assert response.status_code == 404
    assert response.headers["access-control-allow-origin"] == "*"


def test_loader_is_short_lived_and_points_at_the_versioned_bundle(client):
    loader = client.get("/widget.js?id=wgt_x")
    assert loader.headers["cache-control"] == "public, max-age=300"
    assert loader.headers["content-type"].startswith("text/javascript")
    bundle = client.get(bundle_path(client))
    assert bundle.status_code == 200
    assert bundle.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "window.Hookline" in bundle.text


def test_new_bundle_content_means_a_new_address(client, tmp_path, monkeypatch):
    from app.services import delivery

    before = delivery.WidgetScripts().bundle_name
    for name in ("widget.js", "loader.js"):
        (tmp_path / name).write_bytes((delivery.STATIC / name).read_bytes())
    with (tmp_path / "widget.js").open("a") as file:
        file.write("// a new release\n")
    monkeypatch.setattr(delivery, "STATIC", tmp_path)
    after = delivery.WidgetScripts()
    assert after.bundle_name != before
    assert after.bundle_name in after.loader.decode()


def test_old_bundle_address_still_works_but_is_not_kept_for_long(client):
    old = client.get("/assets/widget.0000000000.js")
    assert old.status_code == 200
    assert old.headers["cache-control"] == "public, max-age=300"
    assert client.get("/assets/../config.py").status_code == 404


def test_scripts_are_compressed(client):
    response = client.get(bundle_path(client), headers={"Accept-Encoding": "gzip"})
    assert response.headers["content-encoding"] == "gzip"


def test_head_requests_work(client, widget):
    for path in ("/widget.js", bundle_path(client), f"/widgets/{widget['id']}/config"):
        assert client.head(path).status_code == 200
