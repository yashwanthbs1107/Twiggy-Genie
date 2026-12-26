"""Copy the SQLite data into the Postgres database named in DATABASE_URL.

Stop the backend first, then run from the project folder:

    python -m server.migrate_to_postgres

The SQLite file is only read. Everything is copied in one transaction, so a
failure leaves Postgres as it was.
"""

import os
import sqlite3
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Parents come before the tables that refer to them.
TABLES = [
    "users",
    "restaurants",
    "dishes",
    "carts",
    "cart_items",
    "order_previews",
    "orders",
    "password_resets",
    "conversations",
    "conversation_messages",
    "trace_logs",
]


def create_database_if_missing(url: str) -> None:
    name = conninfo_to_dict(url)["dbname"]

    with psycopg.connect(make_conninfo(url, dbname="postgres"), autocommit=True) as admin:
        if not admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", [name]
        ).fetchone():
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            print(f"Created database {name}.")


def copy_table(source, target, table: str) -> int:
    rows = source.execute(f"SELECT * FROM {table} ORDER BY rowid")
    columns = [column[0] for column in rows.description]
    copy = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, columns)),
    )

    with target.cursor() as cursor, cursor.copy(copy) as writer:
        for row in rows:
            writer.write_row(row)

    # Compare every value, not only the number of rows.
    names = ", ".join(columns)
    before = sorted(map(repr, source.execute(f"SELECT {names} FROM {table}").fetchall()))
    after = sorted(
        map(repr, target.execute(
            sql.SQL("SELECT {} FROM {}").format(
                sql.SQL(", ").join(map(sql.Identifier, columns)),
                sql.Identifier(table),
            )
        ).fetchall())
    )

    if before != after:
        raise RuntimeError(f"{table} does not match after copying; nothing was saved.")

    return len(after)


def main() -> None:
    from server.db import DATABASE_URL, DB_PATH  # Creates the tables.
    from server.services.conversations import ensure_conversation_tables

    ensure_conversation_tables()

    if not DB_PATH.exists():
        sys.exit(f"SQLite file not found: {DB_PATH}")

    source = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
    existing = {
        row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }

    with psycopg.connect(DATABASE_URL) as target:
        if target.execute("SELECT EXISTS (SELECT 1 FROM users)").fetchone()[0]:
            sys.exit("Postgres already has user accounts, so nothing was copied.")

        # Without users there is only the sample catalogue the app adds on startup.
        target.execute(
            sql.SQL("TRUNCATE {}").format(sql.SQL(", ").join(map(sql.Identifier, TABLES)))
        )

        for table in TABLES:
            if table in existing:
                print(f"{table}: {copy_table(source, target, table)} rows")

    print("Done. Everything was copied and checked.")


if __name__ == "__main__":
    if not os.getenv("DATABASE_URL", "").strip():
        sys.exit("Set DATABASE_URL in .env first.")

    create_database_if_missing(os.environ["DATABASE_URL"].strip())
    main()
