"""Open the database safely and create the tables."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from dhaba import config

TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_staff INTEGER NOT NULL DEFAULT 0,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until REAL
);
CREATE TABLE IF NOT EXISTS menu (
    name TEXT PRIMARY KEY,
    price INTEGER NOT NULL,
    cook_seconds REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    dish TEXT NOT NULL REFERENCES menu(name),
    quantity INTEGER NOT NULL,
    total INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'placed'
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id INTEGER NOT NULL REFERENCES orders(id),
    dish TEXT NOT NULL REFERENCES menu(name),
    quantity INTEGER NOT NULL,
    total INTEGER NOT NULL,
    PRIMARY KEY (order_id, dish)
);
"""

# Columns added after the first version, so old databases get them too.
USER_COLUMNS = {
    "is_staff": "INTEGER NOT NULL DEFAULT 0",
    "failed_attempts": "INTEGER NOT NULL DEFAULT 0",
    "locked_until": "REAL",
}

MENU = [
    ("chai", 80, 0.5),
    ("naan", 40, 0.5),
    ("karahi", 1200, 2),
    ("biryani", 350, 1.5),
]


def create_tables() -> None:
    with connect() as db:
        db.executescript(TABLES)
        db.executemany("INSERT OR IGNORE INTO menu VALUES (?, ?, ?)", MENU)
        existing = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
        for column, definition in USER_COLUMNS.items():
            if column not in existing:
                db.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")


@contextmanager
def connect():
    db = sqlite3.connect(config.DB_PATH)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()  # success: save
    except Exception:
        db.rollback()  # error: undo
        raise  # do not hide the error
    finally:
        db.close()  # always
