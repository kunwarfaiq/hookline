"""What happens to a visitor's submission, from checked JSON to stored row."""
import asyncio
import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass

from ..data import jobs, submissions, widgets
from ..data.db import Database, IntegrityError, new_id
from ..errors import Conflict, NotFound
from .geo import GeoLookup
from .rate_limit import RateLimiter
from .spam import HONEYPOT_FIELD, is_spam
from .validation import clean_answers


@dataclass(frozen=True)
class Receipt:
    id: str
    replayed: bool = False


class Submissions:
    def __init__(self, db: Database, geo: GeoLookup, widget_limit: RateLimiter, on_stored: Callable[[], None]):
        self.db = db
        self.geo = geo
        self.widget_limit = widget_limit
        self.on_stored = on_stored

    async def submit(
        self,
        widget_id: str,
        answers: dict[str, str],
        ip: str,
        origin: str | None = None,
        idempotency_key: str | None = None,
    ) -> Receipt:
        # Database calls block, so they run in a thread and never hold up other visitors.
        widget = await asyncio.to_thread(self._widget, widget_id)
        if is_spam(answers):
            await asyncio.to_thread(self._count_spam, widget_id)
            # Looks exactly like a success, so the bot has no reason to try something else.
            return Receipt(new_id("sub"))
        data = clean_answers(widget["fields"], {k: v for k, v in answers.items() if k != HONEYPOT_FIELD})
        # Only real, valid submissions count against the widget. If rejected ones did too, a single
        # attacker could use up the allowance and lock every other visitor out.
        self.widget_limit.check(widget_id)
        location = asdict(await self.geo.locate(ip))
        receipt = await asyncio.to_thread(self._store, widget, data, location, origin, idempotency_key)
        self.on_stored()
        return receipt

    def _widget(self, widget_id: str) -> dict:
        with self.db.read() as conn:
            widget = widgets.public(conn, widget_id)
        if widget is None:
            raise NotFound("Widget not found.")
        return widget

    def _count_spam(self, widget_id: str) -> None:
        try:
            with self.db.write() as conn:
                submissions.count_spam(conn, widget_id)
        except IntegrityError:
            pass  # the widget was deleted a moment ago, so there is nothing left to count for

    def _store(self, widget: dict, data: dict, location: dict, origin: str | None, key: str | None) -> Receipt:
        data_hash = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        earlier = None
        try:
            with self.db.write() as conn:
                stored = submissions.insert(conn, widget, data, data_hash, location, origin, key)
                if stored:
                    jobs.add(conn, stored["id"])
                    return Receipt(stored["id"])
                earlier = submissions.by_idempotency_key(conn, widget["id"], key)
        except IntegrityError:
            pass  # the widget was deleted while we were looking up the location
        if earlier is None:
            raise NotFound("Widget not found.")
        if earlier["data_hash"] != data_hash:
            raise Conflict("This Idempotency-Key was already used for a different submission.")
        return Receipt(earlier["id"], replayed=True)

    def list(self, tenant_id: str, widget_id: str | None, limit: int, offset: int) -> dict:
        with self.db.read() as conn:
            rows, total = submissions.list_for(conn, tenant_id, widget_id, limit, offset)
        return {"submissions": rows, "total": total, "limit": limit, "offset": offset}

    def get(self, tenant_id: str, submission_id: str) -> dict:
        with self.db.read() as conn:
            submission = submissions.get(conn, tenant_id, submission_id)
        if submission is None:
            raise NotFound("Submission not found.")
        return submission
