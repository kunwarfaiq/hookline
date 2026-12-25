"""SQLite access: one short-lived connection per operation, plus the migration runner."""
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"


def timestamp(offset_seconds: float = 0) -> str:
    """UTC time as fixed-width text, so comparing two strings compares the times."""
    moment = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


class Database:
    def __init__(self, path: str):
        self.path = path

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def read(self):
        conn = self._open()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def write(self):
        """One transaction: everything inside is saved together, or not at all."""
        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            conn.close()

    def migrate(self) -> list[str]:
        """Apply every migrations/*.sql file that has not run yet, in name order."""
        applied = []
        conn = self._open()
        try:
            # WAL lets the dashboard read while submissions are being written.
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
            for file in sorted(MIGRATIONS.glob("*.sql")):
                if file.name in done:
                    continue
                try:
                    conn.executescript(
                        f"BEGIN;\n{file.read_text(encoding='utf-8')}\n"
                        f"INSERT INTO schema_migrations VALUES ('{file.name}', '{timestamp()}');\nCOMMIT;"
                    )
                except sqlite3.Error:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
                applied.append(file.name)
        finally:
            conn.close()
        return applied
