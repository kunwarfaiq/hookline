import sqlite3

import pytest

from app.data import tenants, widgets
from app.data.db import Database, timestamp

WIDGET = {"type": "signup_form", "title": "T", "description": "", "fields": [], "button_text": "Go", "display": {}}


@pytest.fixture
def db(tmp_path):
    db = Database(str(tmp_path / "test.db"))
    db.migrate()
    return db


def test_migrations_run_once(db):
    assert db.migrate() == []


def test_failed_transaction_saves_nothing(db):
    with pytest.raises(RuntimeError):
        with db.write() as conn:
            tenants.insert(conn, "A", "a@example.com", "x")
            raise RuntimeError("boom")
    with db.read() as conn:
        assert tenants.by_email(conn, "a@example.com") is None


def test_database_refuses_submission_under_the_wrong_tenant(db):
    with db.write() as conn:
        a = tenants.insert(conn, "A", "a@example.com", "x")
        b = tenants.insert(conn, "B", "b@example.com", "x")
        widget = widgets.insert(conn, a["id"], WIDGET)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with db.write() as conn:
            conn.execute(
                "INSERT INTO submissions (id, tenant_id, widget_id, data, data_hash, created_at)"
                " VALUES ('s1', ?, ?, '{}', 'h', ?)",
                (b["id"], widget["id"], timestamp()),
            )
