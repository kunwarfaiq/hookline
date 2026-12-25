from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.data.db import timestamp
from tests.conftest import new_owner, new_widget
from tests.test_submissions import submit


@pytest.fixture
def owner(client):
    return new_owner(client)


def stats(client, headers, query=""):
    response = client.get(f"/api/stats{query}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_stats_count_per_day_widget_and_country(client, owner):
    busy, quiet = new_widget(client, owner, title="Busy"), new_widget(client, owner, title="Quiet")
    ids = [submit(client, busy).json()["id"] for _ in range(3)]
    submit(client, busy, {"email": "bot@example.com", "fax_number": "1"})
    with client.app.state.db.write() as conn:
        conn.execute("UPDATE submissions SET country = 'Germany', country_code = 'DE' WHERE id != ?", (ids[0],))
        conn.execute("UPDATE submissions SET created_at = ? WHERE id = ?", (timestamp(-2 * 86_400), ids[1]))
        conn.execute("UPDATE submissions SET created_at = ? WHERE id = ?", (timestamp(-40 * 86_400), ids[2]))

    result = stats(client, owner, "?days=7")
    today = datetime.now(timezone.utc).date()
    per_day = {row["day"]: row["submissions"] for row in result["per_day"]}
    assert len(per_day) == 7 and sum(per_day.values()) == result["total"] == 2
    assert per_day[today.isoformat()] == per_day[(today - timedelta(days=2)).isoformat()] == 1
    assert [(w["title"], w["submissions"], w["spam_blocked"]) for w in result["per_widget"]] == [("Busy", 2, 1), ("Quiet", 0, 0)]
    assert {(c["country"], c["submissions"]) for c in result["per_country"]} == {("Germany", 1), (None, 1)}

    assert stats(client, owner, "?days=60")["total"] == 3
    assert stats(client, owner, f"?widget_id={quiet['id']}")["total"] == 0


def test_stats_never_include_another_tenant(client, owner):
    widget = new_widget(client, owner)
    submit(client, widget)
    other = new_owner(client, "other@example.com")
    for query in ("", f"?widget_id={widget['id']}"):
        result = stats(client, other, query)
        assert (result["total"], result["per_widget"], result["per_country"]) == (0, [], [])
    listed = client.get(f"/api/submissions?widget_id={widget['id']}", headers=other).json()
    assert (listed["submissions"], listed["total"]) == ([], 0)


def test_failed_notifications_are_visible_to_the_owner(make_app):
    client = TestClient(make_app())  # no `with`, so the background worker does not touch the job
    owner = new_owner(client)
    submit(client, new_widget(client, owner))
    with client.app.state.db.write() as conn:
        conn.execute("UPDATE jobs SET status = 'dead'")
    assert stats(client, owner)["failed_notifications"] == 1


def test_submissions_are_paged_newest_first(client, owner):
    widget = new_widget(client, owner)
    ids = [submit(client, widget).json()["id"] for _ in range(5)]
    page = client.get("/api/submissions?limit=2&offset=1", headers=owner).json()
    assert [row["id"] for row in page["submissions"]] == [ids[3], ids[2]]
    assert page["total"] == 5


@pytest.mark.parametrize("path", ["/api/stats", "/api/submissions", "/api/submissions/sub_x"])
def test_dashboard_data_needs_a_login(client, path):
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("path", ["/api/stats?days=0", "/api/stats?days=9999", "/api/submissions?limit=101", "/api/submissions?offset=-1", "/api/submissions?limit=x"])
def test_silly_query_values_are_422(client, owner, path):
    assert client.get(path, headers=owner).status_code == 422


def test_dashboard_page_forbids_inline_scripts(client):
    page = client.get("/dashboard")
    assert page.status_code == 200
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert "innerHTML =" not in client.get("/dashboard.js").text
