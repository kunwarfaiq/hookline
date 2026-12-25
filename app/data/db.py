"""What every database module shares, and the choice between SQLite and PostgreSQL.

The SQL in this folder runs on both. SQLite needs no setup and is the default. PostgreSQL is used
when DATABASE_URL is set, for hosts that wipe local files on every restart.
"""
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


class IntegrityError(Exception):
    """The database refused a row that breaks its rules, such as one for a deleted widget."""


class Database:
    """Both kinds offer the same four things."""

    def read(self):
        """`with db.read() as conn:` for queries that change nothing."""
        raise NotImplementedError

    def write(self):
        """`with db.write() as conn:` is one transaction: all of it is saved, or none of it."""
        raise NotImplementedError

    def migrate(self) -> list[str]:
        """Apply every migration file that has not run yet, in name order."""
        raise NotImplementedError

    def close(self) -> None:
        pass


def open_database(settings) -> Database:
    if settings.database_url:
        from .postgres import PostgresDatabase

        return PostgresDatabase(settings.database_url)
    from .sqlite import SqliteDatabase

    return SqliteDatabase(settings.database_path)


def pending_migrations(conn, folder: Path) -> list[Path]:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
    return [file for file in sorted(folder.glob("*.sql")) if file.name not in done]


def timestamp(offset_seconds: float = 0) -> str:
    """UTC time as fixed-width text, so comparing two strings compares the times."""
    moment = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return moment.strftime(TIME_FORMAT)


def seconds_until(moment: str) -> float:
    due = datetime.strptime(moment, TIME_FORMAT).replace(tzinfo=timezone.utc)
    return max(0.0, (due - datetime.now(timezone.utc)).total_seconds())


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"
