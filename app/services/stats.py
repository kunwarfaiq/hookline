"""The numbers on the owner's dashboard. Days are counted in UTC."""
from datetime import datetime, timedelta, timezone

from ..data import stats
from ..data.db import Database


class Stats:
    def __init__(self, db: Database):
        self.db = db

    def summary(self, tenant_id: str, days: int, widget_id: str | None = None) -> dict:
        today = datetime.now(timezone.utc).date()
        period = [(today - timedelta(days=n)).isoformat() for n in reversed(range(days))]
        scope = (tenant_id, period[0], widget_id)
        with self.db.read() as conn:
            counts = stats.per_day(conn, *scope)
            return {
                "days": days,
                "total": sum(counts.values()),
                # Quiet days are included as zeros, so a gap in the data is visible.
                "per_day": [{"day": day, "submissions": counts.get(day, 0)} for day in period],
                "per_widget": stats.per_widget(conn, *scope),
                "per_country": stats.per_country(conn, *scope),
                "failed_notifications": stats.failed_notifications(conn, *scope),
            }
