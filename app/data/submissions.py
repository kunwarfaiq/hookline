"""SQL for submissions."""
import json

from .db import new_id, timestamp


def _to_dict(row) -> dict | None:
    if row is None:
        return None
    submission = dict(row)
    submission["data"] = json.loads(submission["data"])
    return submission


def insert(
    conn,
    widget: dict,
    data: dict,
    data_hash: str,
    location: dict,
    origin: str | None = None,
    idempotency_key: str | None = None,
) -> dict | None:
    """`location` holds country, country_code, city and geo_provider. Any of them may be None.

    Returns None if this idempotency key was already used. The unique rule in the database decides,
    so two retries that arrive at the same moment cannot both be stored.
    """
    submission = {
        "id": new_id("sub"),
        "tenant_id": widget["tenant_id"],
        "widget_id": widget["id"],
        "data": data,
        "data_hash": data_hash,
        **location,
        "origin": origin,
        "idempotency_key": idempotency_key,
        "created_at": timestamp(),
    }
    added = conn.execute(
        "INSERT INTO submissions (id, tenant_id, widget_id, data, data_hash, country, country_code, city,"
        " geo_provider, origin, idempotency_key, created_at) VALUES (:id, :tenant_id, :widget_id, :data,"
        " :data_hash, :country, :country_code, :city, :geo_provider, :origin, :idempotency_key, :created_at)"
        " ON CONFLICT (widget_id, idempotency_key) DO NOTHING",
        {**submission, "data": json.dumps(data)},
    )
    return submission if added.rowcount else None


def by_idempotency_key(conn, widget_id: str, key: str) -> dict | None:
    return _to_dict(
        conn.execute(
            "SELECT * FROM submissions WHERE widget_id = ? AND idempotency_key = ?", (widget_id, key)
        ).fetchone()
    )


def count_spam(conn, widget_id: str) -> None:
    """One counter per widget per day, so a spam flood cannot fill the disk."""
    conn.execute(
        "INSERT INTO spam_blocked (widget_id, day, count) VALUES (?, ?, 1)"
        " ON CONFLICT (widget_id, day) DO UPDATE SET count = spam_blocked.count + 1",
        (widget_id, timestamp()[:10]),
    )


OWNER_COLUMNS = "id, widget_id, data, country, country_code, city, geo_provider, origin, created_at"


def list_for(conn, tenant_id: str, widget_id: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
    where, params = "tenant_id = ?", [tenant_id]
    if widget_id:
        where, params = f"{where} AND widget_id = ?", [*params, widget_id]
    total = conn.execute(f"SELECT count(*) AS n FROM submissions WHERE {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {OWNER_COLUMNS} FROM submissions WHERE {where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
        [*params, limit, offset],
    )
    return [_to_dict(row) for row in rows], total


def get(conn, tenant_id: str, submission_id: str) -> dict | None:
    return _to_dict(
        conn.execute(
            f"SELECT {OWNER_COLUMNS} FROM submissions WHERE id = ? AND tenant_id = ?", (submission_id, tenant_id)
        ).fetchone()
    )
