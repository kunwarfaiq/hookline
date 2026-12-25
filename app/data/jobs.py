"""SQL for the notification queue: one job per submission."""
import json

from .db import timestamp


def add(conn, submission_id: str) -> None:
    conn.execute(
        "INSERT INTO jobs (submission_id, status, run_at) VALUES (?, 'pending', ?)", (submission_id, timestamp())
    )


def claim(conn) -> dict | None:
    """Take the oldest due job and return everything needed to send it.

    The status is checked twice on purpose. If two copies of the app reach for the same job, the
    second one waits for the first, sees it is no longer pending, and leaves with nothing.
    """
    taken = conn.execute(
        "UPDATE jobs SET status = 'running', attempts = attempts + 1 WHERE status = 'pending' AND id = ("
        " SELECT id FROM jobs WHERE status = 'pending' AND run_at <= ? ORDER BY run_at LIMIT 1) RETURNING id",
        (timestamp(),),
    ).fetchall()
    if not taken:
        return None
    job = dict(
        conn.execute(
            "SELECT j.id, j.attempts, j.submission_id, s.data, w.title, w.fields, t.email AS owner_email"
            " FROM jobs j JOIN submissions s ON s.id = j.submission_id"
            " JOIN widgets w ON w.id = s.widget_id JOIN tenants t ON t.id = s.tenant_id WHERE j.id = ?",
            (taken[0]["id"],),
        ).fetchone()
    )
    return {**job, "data": json.loads(job["data"]), "fields": json.loads(job["fields"])}


def next_due(conn) -> str | None:
    return conn.execute("SELECT min(run_at) AS run_at FROM jobs WHERE status = 'pending'").fetchone()["run_at"]


def finish(conn, job_id: int) -> None:
    conn.execute("UPDATE jobs SET status = 'done', last_error = NULL WHERE id = ?", (job_id,))


def retry(conn, job_id: int, delay_seconds: float, error: str) -> None:
    conn.execute(
        "UPDATE jobs SET status = 'pending', run_at = ?, last_error = ? WHERE id = ?",
        (timestamp(delay_seconds), error, job_id),
    )


def give_up(conn, job_id: int, error: str) -> None:
    conn.execute("UPDATE jobs SET status = 'dead', last_error = ? WHERE id = ?", (error, job_id))


def release_interrupted(conn) -> int:
    """Jobs still marked running at startup were cut off by a crash or restart."""
    return conn.execute("UPDATE jobs SET status = 'pending' WHERE status = 'running'").rowcount
