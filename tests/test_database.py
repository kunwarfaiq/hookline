import pytest

from app.config import Settings
from app.data import tenants, widgets
from app.data.db import IntegrityError, open_database, timestamp

WIDGET = {"type": "signup_form", "title": "T", "description": "", "fields": [], "button_text": "Go", "display": {}}


@pytest.fixture
def db(database):
    db = open_database(Settings(**database))
    db.migrate()
    yield db
    db.close()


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
    with pytest.raises(IntegrityError, match="(?i)foreign key"):
        with db.write() as conn:
            conn.execute(
                "INSERT INTO submissions (id, tenant_id, widget_id, data, data_hash, created_at)"
                " VALUES ('s1', ?, ?, '{}', 'h', ?)",
                (b["id"], widget["id"], timestamp()),
            )
