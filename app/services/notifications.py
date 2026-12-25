"""Tells the widget's owner about a new submission, in the background.

The job is saved in the same transaction as the submission, so none is ever forgotten, and the
visitor has their answer before any email is attempted. A broken mail server only delays emails.
"""
import asyncio
import logging

from ..data import jobs
from ..data.db import Database, seconds_until
from .email import SendEmail

log = logging.getLogger("hookline.notifications")


class Notifications:
    def __init__(self, db: Database, send: SendEmail, max_attempts: int, retry_seconds: float):
        self.db = db
        self.send = send
        self.max_attempts = max_attempts
        self.retry_seconds = retry_seconds
        self._new_job = asyncio.Event()

    def wake(self) -> None:
        """Called after each new submission."""
        self._new_job.set()

    def run_next(self) -> bool:
        """Send one waiting notification. Returns False when there is nothing to do."""
        with self.db.write() as conn:
            job = jobs.claim(conn)
        if job is None:
            return False
        try:
            self.send(job["owner_email"], f"New submission: {job['title']}", self._body(job))
        except Exception as error:
            self._failed(job, f"{type(error).__name__}: {error}"[:300])
        else:
            with self.db.write() as conn:
                jobs.finish(conn, job["id"])
        return True

    def _failed(self, job: dict, error: str) -> None:
        with self.db.write() as conn:
            if job["attempts"] < self.max_attempts:
                delay = self.retry_seconds * 2 ** (job["attempts"] - 1)
                jobs.retry(conn, job["id"], delay, error)
                log.warning("notification for %s failed, retry in %gs (%s)", job["submission_id"], delay, error)
            else:
                jobs.give_up(conn, job["id"], error)
                log.error(
                    "ALERT: notification for %s given up after %d attempts. The submission itself is safe. (%s)",
                    job["submission_id"], job["attempts"], error,
                )

    @staticmethod
    def _body(job: dict) -> str:
        labels = {field["name"]: field["label"] for field in job["fields"]}
        answers = [f"{labels.get(name, name)}: {value}" for name, value in job["data"].items()]
        return "\n".join([*answers, "", f"Submission {job['submission_id']}"])

    async def run_forever(self) -> None:
        """Works through the queue, then sleeps until a retry is due or a new submission arrives.

        It does not keep asking the database for work, because that would stop a free database
        from ever going to sleep and use up its monthly hours.
        """
        released = False
        while True:
            self._new_job.clear()
            try:
                if not released:
                    await asyncio.to_thread(self._release_interrupted)
                    released = True
                while await asyncio.to_thread(self.run_next):
                    pass
                pause = await asyncio.to_thread(self._seconds_to_next)
            except Exception:  # a locked database, for example, must not end the worker for good
                log.exception("notification worker hit an unexpected error")
                pause = 5
            try:
                await asyncio.wait_for(self._new_job.wait(), pause)
            except TimeoutError:
                pass

    def _seconds_to_next(self) -> float | None:
        """None means nothing is waiting."""
        with self.db.read() as conn:
            due = jobs.next_due(conn)
        return seconds_until(due) if due else None

    def _release_interrupted(self) -> None:
        with self.db.write() as conn:
            jobs.release_interrupted(conn)
