"""SQL for the owner's numbers. Every query is limited to one tenant."""


def _scope(tenant_id: str, since: str, widget_id: str | None) -> tuple[str, list]:
    if widget_id:
        return "tenant_id = ? AND created_at >= ? AND widget_id = ?", [tenant_id, since, widget_id]
    return "tenant_id = ? AND created_at >= ?", [tenant_id, since]


def per_day(conn, tenant_id: str, since: str, widget_id: str | None) -> dict[str, int]:
    where, params = _scope(tenant_id, since, widget_id)
    rows = conn.execute(
        f"SELECT substr(created_at, 1, 10) AS day, count(*) AS n FROM submissions WHERE {where} GROUP BY day", params
    )
    return {row["day"]: row["n"] for row in rows}


def per_country(conn, tenant_id: str, since: str, widget_id: str | None) -> list[dict]:
    where, params = _scope(tenant_id, since, widget_id)
    rows = conn.execute(
        f"SELECT country, country_code, count(*) AS submissions FROM submissions WHERE {where}"
        " GROUP BY country, country_code ORDER BY submissions DESC, country",
        params,
    )
    return [dict(row) for row in rows]


def per_widget(conn, tenant_id: str, since: str, widget_id: str | None) -> list[dict]:
    """Widgets without any submissions are listed too, with a zero."""
    rows = conn.execute(
        "SELECT w.id AS widget_id, w.title, w.type,"
        " (SELECT count(*) FROM submissions s WHERE s.widget_id = w.id AND s.created_at >= :since) AS submissions,"
        " (SELECT coalesce(sum(count), 0) FROM spam_blocked b WHERE b.widget_id = w.id AND b.day >= :since) AS spam_blocked,"
        " (SELECT max(created_at) FROM submissions s WHERE s.widget_id = w.id) AS last_submission_at"
        " FROM widgets w WHERE w.tenant_id = :tenant AND (CAST(:widget AS TEXT) IS NULL OR w.id = :widget)"
        " ORDER BY submissions DESC, w.title",
        {"since": since, "tenant": tenant_id, "widget": widget_id},
    )
    return [dict(row) for row in rows]


def failed_notifications(conn, tenant_id: str, since: str, widget_id: str | None) -> int:
    where, params = _scope(tenant_id, since, widget_id)
    return conn.execute(
        f"SELECT count(*) AS n FROM jobs WHERE status = 'dead' AND submission_id IN (SELECT id FROM submissions WHERE {where})",
        params,
    ).fetchone()["n"]
