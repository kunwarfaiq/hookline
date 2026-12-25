"""SQL for tenants and their login sessions."""
from .db import new_id, timestamp


def insert(conn, name: str, email: str, password_hash: str) -> dict | None:
    """Returns None if the email is already taken."""
    tenant = {"id": new_id("ten"), "name": name, "email": email, "created_at": timestamp()}
    added = conn.execute(
        "INSERT INTO tenants (id, name, email, password_hash, created_at)"
        " VALUES (:id, :name, :email, :password_hash, :created_at) ON CONFLICT DO NOTHING",
        {**tenant, "password_hash": password_hash},
    )
    return tenant if added.rowcount else None


def by_email(conn, email: str):
    return conn.execute("SELECT * FROM tenants WHERE email = ?", (email,)).fetchone()


def insert_session(conn, token_hash: str, tenant_id: str, expires_at: str) -> None:
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (timestamp(),))
    conn.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token_hash, tenant_id, expires_at))


def by_session(conn, token_hash: str):
    return conn.execute(
        "SELECT t.id, t.name, t.email FROM sessions s JOIN tenants t ON t.id = s.tenant_id"
        " WHERE s.token_hash = ? AND s.expires_at > ?",
        (token_hash, timestamp()),
    ).fetchone()


def delete_session(conn, token_hash: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
