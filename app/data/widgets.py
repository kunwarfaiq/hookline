"""SQL for widgets. Every owner query takes a tenant_id; only `public` does not."""
import json

from .db import new_id, timestamp

JSON_COLUMNS = ("fields", "display")


def _to_dict(row) -> dict | None:
    if row is None:
        return None
    widget = dict(row)
    for column in JSON_COLUMNS:
        widget[column] = json.loads(widget[column])
    return widget


def _to_columns(values: dict) -> dict:
    return {k: json.dumps(v) if k in JSON_COLUMNS else v for k, v in values.items()}


def insert(conn, tenant_id: str, values: dict, widget_id: str | None = None) -> dict:
    now = timestamp()
    widget = {"id": widget_id or new_id("wgt"), "tenant_id": tenant_id, **values, "created_at": now, "updated_at": now}
    conn.execute(
        "INSERT INTO widgets (id, tenant_id, type, title, description, fields, button_text, display,"
        " created_at, updated_at) VALUES (:id, :tenant_id, :type, :title, :description, :fields,"
        " :button_text, :display, :created_at, :updated_at)",
        _to_columns(widget),
    )
    return widget


def list_for(conn, tenant_id: str) -> list[dict]:
    rows = conn.execute("SELECT * FROM widgets WHERE tenant_id = ? ORDER BY created_at DESC, id", (tenant_id,))
    return [_to_dict(row) for row in rows]


def get(conn, tenant_id: str, widget_id: str) -> dict | None:
    return _to_dict(
        conn.execute("SELECT * FROM widgets WHERE id = ? AND tenant_id = ?", (widget_id, tenant_id)).fetchone()
    )


def public(conn, widget_id: str) -> dict | None:
    """Look a widget up without a tenant, for the endpoints that websites call."""
    return _to_dict(conn.execute("SELECT * FROM widgets WHERE id = ?", (widget_id,)).fetchone())


def update(conn, tenant_id: str, widget_id: str, values: dict) -> bool:
    cursor = conn.execute(
        "UPDATE widgets SET type = :type, title = :title, description = :description, fields = :fields,"
        " button_text = :button_text, display = :display, updated_at = :updated_at"
        " WHERE id = :id AND tenant_id = :tenant_id",
        {**_to_columns(values), "updated_at": timestamp(), "id": widget_id, "tenant_id": tenant_id},
    )
    return cursor.rowcount == 1


def delete(conn, tenant_id: str, widget_id: str) -> bool:
    return conn.execute("DELETE FROM widgets WHERE id = ? AND tenant_id = ?", (widget_id, tenant_id)).rowcount == 1
