"""PostgreSQL, through a small pool of connections. Used when DATABASE_URL is set."""
import re
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .db import MIGRATIONS, Database, IntegrityError, pending_migrations, timestamp

MIGRATION_LOCK = 7305  # any number, as long as every copy of the app uses the same one


class Connection:
    """The SQL in this folder marks its values with ? and :name. psycopg expects %s and %(name)s."""

    def __init__(self, raw: psycopg.Connection):
        self.raw = raw

    def execute(self, sql: str, params=None) -> psycopg.Cursor:
        return self.raw.execute(re.sub(r":(\w+)", r"%(\1)s", sql).replace("?", "%s"), params)


class PostgresDatabase(Database):
    def __init__(self, url: str):
        self.pool = ConnectionPool(
            url,
            min_size=0,
            max_size=5,
            num_workers=1,
            timeout=15,
            # Free databases go to sleep and drop their connections. Test each one before using it.
            check=ConnectionPool.check_connection,
            # No prepared statements, because they do not survive Neon's pooled address.
            kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None},
            open=True,
        )

    @contextmanager
    def read(self):
        with self.pool.connection() as conn:
            yield Connection(conn)

    @contextmanager
    def write(self):
        try:
            with self.pool.connection() as conn, conn.transaction():
                yield Connection(conn)
        except psycopg.IntegrityError as error:
            raise IntegrityError(str(error)) from error

    def migrate(self) -> list[str]:
        applied = []
        with self.write() as conn:
            # During a deploy the old and the new copy overlap. Only one may migrate at a time.
            conn.execute("SELECT pg_advisory_xact_lock(?)", (MIGRATION_LOCK,))
            for file in pending_migrations(conn, MIGRATIONS / "postgres"):
                conn.raw.execute(file.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations VALUES (?, ?)", (file.name, timestamp()))
                applied.append(file.name)
        return applied

    def close(self) -> None:
        self.pool.close()
