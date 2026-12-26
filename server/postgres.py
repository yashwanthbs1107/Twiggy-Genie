"""Postgres backend with the same interface as the SQLite one in db.py."""

from contextlib import contextmanager
from contextvars import ContextVar

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

# Any fixed number works; it identifies the lock used by transaction().
TRANSACTION_LOCK_ID = 7201

# The app stores times as UTC text, for example "2026-01-31 18:05:00".
_NOW = "to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"


def to_postgres(sql: str) -> str:
    """Translate the few SQLite-only expressions the app uses."""
    return (
        sql.replace("datetime('now')", _NOW)
        .replace("rowid", "seq")
        .replace("?", "%s")
    )


class Statement:

    def __init__(self, database, sql):
        self.database = database
        self.sql = to_postgres(sql)

    def all(self, *params):
        with self.database.connection() as connection:
            return connection.execute(self.sql, params).fetchall()

    def get(self, *params):
        with self.database.connection() as connection:
            return connection.execute(self.sql, params).fetchone()

    def run(self, *params):
        with self.database.connection() as connection:
            return {"changes": connection.execute(self.sql, params).rowcount}

    def run_many(self, rows):
        with self.database.connection() as connection:
            connection.cursor().executemany(self.sql, rows)


class PostgresDatabase:

    def __init__(self, url):
        self.pool = ConnectionPool(
            url,
            min_size=1,
            max_size=10,
            open=True,
            # Hosted databases close connections that were idle for some minutes.
            check=ConnectionPool.check_connection,
            kwargs={
                "autocommit": True,
                "row_factory": dict_row,
                # Hosted databases share connections, so nothing may stay behind on one.
                "prepare_threshold": None,
            },
        )
        self.pool.wait(timeout=15)
        self._in_transaction = ContextVar("postgres_transaction", default=None)
        print("[database] Connected: Postgres")

    @contextmanager
    def connection(self):
        """The open transaction's connection, or one from the pool."""
        current = self._in_transaction.get()

        if current is not None:
            yield current
        else:
            with self.pool.connection() as connection:
                yield connection

    def prepare(self, sql):
        return Statement(self, sql)

    def exec(self, sql):
        # In a transaction, so servers that start together don't create a table twice.
        with self.transaction() as connection:
            connection.execute(to_postgres(sql))

    @contextmanager
    def transaction(self):
        """
        Execute multiple database operations atomically.

        Like SQLite, only one transaction runs at a time, so checks made
        inside it (is this preview unused?) still hold when it writes.
        """
        with self.connection() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(%s)", [TRANSACTION_LOCK_ID]
            )
            token = self._in_transaction.set(connection)

            try:
                yield connection
            finally:
                self._in_transaction.reset(token)

    def close(self):
        self.pool.close()
