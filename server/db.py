
import os
import random
import sqlite3
import string
import time

from pathlib import Path
from threading import RLock
from contextlib import contextmanager


# ---------------------------------------------------------
# Database configuration
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

configured_db_path = Path(
    os.getenv("DB_PATH", "twiggy.sqlite3")
)

if not configured_db_path.is_absolute():
    configured_db_path = BASE_DIR / configured_db_path

DB_PATH = configured_db_path.resolve()

# Postgres is used when DATABASE_URL is set, and the SQLite file otherwise.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

_lock = RLock()


# ---------------------------------------------------------
# Statement compatibility
# ---------------------------------------------------------

class Statement:

    def __init__(self, database, sql):
        self.database = database
        self.sql = sql

    def all(self, *params):
        with _lock:
            cursor = self.database.connection.execute(
                self.sql, params
            )
            return [dict(row) for row in cursor.fetchall()]

    def get(self, *params):
        with _lock:
            cursor = self.database.connection.execute(
                self.sql, params
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def run(self, *params):
        with _lock:
            cursor = self.database.connection.execute(
                self.sql, params
            )

            # Explicit transactions are committed by their
            # transaction context manager.
            #
            # Outside a transaction, isolation_level=None
            # provides SQLite autocommit behavior.

            if not self.database.connection.in_transaction:
                self.database.connection.commit()

            return {
                "changes": cursor.rowcount,
                "lastInsertRowid": cursor.lastrowid,
            }

    def run_many(self, rows):
        with _lock:
            self.database.connection.executemany(self.sql, rows)


# ---------------------------------------------------------
# Database wrapper
# ---------------------------------------------------------

class Database:

    def __init__(self, path):
        self.path = str(path)

        if (
            os.getenv("SEED_FRESH") == "1"
            and Path(self.path).exists()
        ):
            Path(self.path).unlink()

        self.connection = sqlite3.connect(
            self.path,
            check_same_thread=False,
            timeout=30,
            isolation_level=None,
        )

        self.connection.row_factory = sqlite3.Row

        self.connection.execute("PRAGMA journal_mode = WAL")
        self.connection.execute("PRAGMA foreign_keys = ON")

        print(f"[database] Connected: {Path(self.path).resolve()}")

    def prepare(self, sql):
        return Statement(self, sql)

    def exec(self, sql):
        with _lock:
            self.connection.executescript(sql)
            self.connection.commit()

    def pragma(self, value):
        with _lock:
            return self.connection.execute(
                f"PRAGMA {value}"
            ).fetchall()

    @contextmanager
    def transaction(self):
        """
        Execute multiple database operations atomically.

        Nested transactions use SQLite savepoints.
        The lock remains held for the complete transaction.
        """

        with _lock:

            nested = self.connection.in_transaction

            savepoint = (
                f"sp_{int(time.time() * 1000000)}_"
                f"{random.randint(1000, 9999)}"
            )

            if nested:
                self.connection.execute(
                    f"SAVEPOINT {savepoint}"
                )
            else:
                self.connection.execute("BEGIN IMMEDIATE")

            try:
                yield self.connection

                if nested:
                    self.connection.execute(
                        f"RELEASE SAVEPOINT {savepoint}"
                    )
                else:
                    self.connection.commit()

            except Exception:

                if nested:
                    self.connection.execute(
                        f"ROLLBACK TO SAVEPOINT {savepoint}"
                    )
                    self.connection.execute(
                        f"RELEASE SAVEPOINT {savepoint}"
                    )
                else:
                    self.connection.rollback()

                raise

    def close(self):
        with _lock:
            self.connection.close()


# ---------------------------------------------------------
# Initialize database
# ---------------------------------------------------------

if DATABASE_URL:
    from server.postgres import PostgresDatabase

    db = PostgresDatabase(DATABASE_URL)
else:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = Database(DB_PATH)

db.exec("""
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    password_hash TEXT,
    name TEXT,
    city TEXT,
    address TEXT,
    diet TEXT CHECK (
        diet IS NULL OR
        diet IN ('veg', 'jain', 'eggetarian', 'nonveg')
    ),
    allergens TEXT NOT NULL DEFAULT '[]',
    budget INTEGER DEFAULT NULL,
    is_eval_user INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS restaurants (
    id TEXT PRIMARY KEY,
    name TEXT,
    city TEXT,
    cuisine TEXT,
    description TEXT,
    lat DOUBLE PRECISION,
    lng DOUBLE PRECISION,
    rating DOUBLE PRECISION,
    open_hours TEXT,
    is_open INTEGER,
    price_band INTEGER
);

CREATE TABLE IF NOT EXISTS dishes (
    id TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    name TEXT,
    veg_type TEXT,
    jain_friendly INTEGER,
    spice_level INTEGER,
    allergens TEXT NOT NULL DEFAULT '[]',
    price INTEGER,
    prep_minutes INTEGER,
    rating DOUBLE PRECISION
);

CREATE INDEX IF NOT EXISTS idx_dishes_restaurant
ON dishes(restaurant_id);

CREATE TABLE IF NOT EXISTS carts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    restaurant_id TEXT REFERENCES restaurants(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_cart_per_user
ON carts(user_id);

CREATE TABLE IF NOT EXISTS cart_items (
    id TEXT PRIMARY KEY,
    cart_id TEXT NOT NULL REFERENCES carts(id),
    dish_id TEXT NOT NULL REFERENCES dishes(id),
    qty INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_cart_items_cart
ON cart_items(cart_id);

CREATE TABLE IF NOT EXISTS order_previews (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    items_json TEXT NOT NULL,
    total INTEGER NOT NULL,
    eta_minutes INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    items_json TEXT NOT NULL,
    total INTEGER NOT NULL,
    eta_minutes INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PLACED',
    placed_at TEXT NOT NULL DEFAULT (datetime('now')),
    cancelled_at TEXT
);

CREATE TABLE IF NOT EXISTS trace_logs (
    id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    session_id TEXT,
    user_id TEXT,
    component TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_name TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'info',
    duration_ms INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_trace_logs_trace_id
ON trace_logs(trace_id);

CREATE INDEX IF NOT EXISTS idx_trace_logs_user_created
ON trace_logs(user_id, created_at);

CREATE INDEX IF NOT EXISTS idx_trace_logs_component_status
ON trace_logs(component, status);

CREATE TABLE IF NOT EXISTS password_resets (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    created_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL,
    used_at BIGINT
);

CREATE INDEX IF NOT EXISTS idx_password_resets_user
ON password_resets(user_id);
""")


# ---------------------------------------------------------
# User preferences migration
# ---------------------------------------------------------

def migrate_user_preferences():
    """
    Update SQLite files created before preferences became optional.

    Allow new accounts to register without food preferences.
    Preserve existing user records and related table references.
    """

    with _lock:

        columns = {
            row["name"]: row
            for row in db.connection.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        }

        needs_migration = any(
            columns[field]["notnull"]
            for field in ("city", "diet", "budget")
        )

        if not needs_migration:
            return

        db.connection.execute("PRAGMA foreign_keys = OFF")

        try:
            db.connection.execute("BEGIN IMMEDIATE")

            db.connection.execute("""
                CREATE TABLE users_new (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE,
                    password_hash TEXT,
                    name TEXT,
                    city TEXT,
                    address TEXT,
                    diet TEXT CHECK (
                        diet IS NULL OR
                        diet IN ('veg', 'jain', 'eggetarian', 'nonveg')
                    ),
                    allergens TEXT NOT NULL DEFAULT '[]',
                    budget INTEGER DEFAULT NULL,
                    is_eval_user INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                )
            """)

            db.connection.execute("""
                INSERT INTO users_new (
                    id, email, password_hash, name, city,
                    address, diet, allergens, budget,
                    is_eval_user, created_at
                )
                SELECT
                    id, email, password_hash, name, city,
                    address, diet, allergens, budget,
                    is_eval_user, created_at
                FROM users
            """)

            db.connection.execute("DROP TABLE users")

            db.connection.execute(
                "ALTER TABLE users_new RENAME TO users"
            )

            db.connection.commit()

        except Exception:
            db.connection.rollback()
            raise

        finally:
            db.connection.execute("PRAGMA foreign_keys = ON")


if DATABASE_URL:
    # Postgres has no rowid; this keeps rows from the same second in order.
    db.exec("""
        ALTER TABLE trace_logs
        ADD COLUMN IF NOT EXISTS seq BIGINT GENERATED BY DEFAULT AS IDENTITY
    """)
else:
    migrate_user_preferences()


# ---------------------------------------------------------
# ID generator
# ---------------------------------------------------------

def uid(prefix: str) -> str:

    random_part = "".join(
        # Ids such as confirmation ids must not be guessable.
        random.SystemRandom().choices(
            string.ascii_lowercase + string.digits,
            k=8,
        )
    )

    timestamp = format(
        int(time.time() * 1000),
        "x",
    )

    return f"{prefix}_{random_part}{timestamp}"
