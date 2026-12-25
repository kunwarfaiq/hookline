"""SQLite: one file, one short-lived connection per operation."""
import sqlite3
from contextlib import contextmanager

from .db import MIGRATIONS, Database, IntegrityError, pending_migrations, timestamp


class SqliteDatabase(Database):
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
        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as error:
            raise IntegrityError(str(error)) from error
        finally:
            conn.close()

    def migrate(self) -> list[str]:
        applied = []
        with self.read() as conn:
            # WAL lets the dashboard read while submissions are being written.
            conn.execute("PRAGMA journal_mode = WAL")
            for file in pending_migrations(conn, MIGRATIONS / "sqlite"):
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
        return applied
