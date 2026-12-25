"""What happens to a visitor's submission, from checked JSON to stored row."""
import asyncio
import hashlib
import json
from dataclasses import dataclass

from ..data import submissions, widgets
from ..data.db import Database
from ..errors import Conflict, NotFound
from .validation import clean_answers


@dataclass(frozen=True)
class Receipt:
    id: str
    replayed: bool = False


class Submissions:
    def __init__(self, db: Database):
        self.db = db

    async def submit(
        self, widget_id: str, answers: dict[str, str], origin: str | None = None, idempotency_key: str | None = None
    ) -> Receipt:
        # Database calls block, so they run in a thread and never hold up other visitors.
        widget = await asyncio.to_thread(self._widget, widget_id)
        data = clean_answers(widget["fields"], answers)
        return await asyncio.to_thread(self._store, widget, data, origin, idempotency_key)

    def _widget(self, widget_id: str) -> dict:
        with self.db.read() as conn:
            widget = widgets.public(conn, widget_id)
        if widget is None:
            raise NotFound("Widget not found.")
        return widget

    def _store(self, widget: dict, data: dict, origin: str | None, key: str | None) -> Receipt:
        data_hash = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        # write() holds the only write lock, so two retries arriving together cannot both insert.
        with self.db.write() as conn:
            earlier = submissions.by_idempotency_key(conn, widget["id"], key) if key else None
            if earlier:
                if earlier["data_hash"] != data_hash:
                    raise Conflict("This Idempotency-Key was already used for a different submission.")
                return Receipt(earlier["id"], replayed=True)
            stored = submissions.insert(conn, widget, data, data_hash, origin, key)
        return Receipt(stored["id"])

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
