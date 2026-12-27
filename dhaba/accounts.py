"""Register and log in. Passwords are stored only as Argon2 hashes."""
import logging
import sqlite3
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from dhaba.database import connect
from dhaba.errors import DhabaError, LoginFailed, UsernameTaken
from dhaba.models import User

logger = logging.getLogger(__name__)
hasher = PasswordHasher()

MAX_FAILED_ATTEMPTS = 5
LOCK_SECONDS = 60


def _now() -> float:
    return time.time()


def register(username: str, password: str, is_staff: bool = False) -> User:
    if len(password) < 8:
        raise DhabaError("Password must be at least 8 characters long")

    password_hash = hasher.hash(password)

    with connect() as db:
        try:
            cursor = db.execute(
                "INSERT INTO users (username, password_hash, is_staff)"
                " VALUES (?, ?, ?)",
                (username, password_hash, int(is_staff)),
            )
        except sqlite3.IntegrityError as error:
            raise UsernameTaken(username) from error

    return User(id=cursor.lastrowid, username=username, is_staff=is_staff)


def login(username: str, password: str) -> User:
    now = _now()
    failed: LoginFailed | None = None
    cause: Exception | None = None
    row = None

    with connect() as db:
        row = db.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        if row is None:
            failed = LoginFailed()
        elif row["locked_until"] is not None and row["locked_until"] > now:
            # Still locked: refuse even the correct password until time is up.
            failed = LoginFailed()
        else:
            try:
                hasher.verify(row["password_hash"], password)
            except VerifyMismatchError as error:
                cause = error
                failed = LoginFailed()
                attempts = row["failed_attempts"] + 1
                if attempts >= MAX_FAILED_ATTEMPTS:
                    db.execute(
                        "UPDATE users SET failed_attempts = 0,"
                        " locked_until = ? WHERE id = ?",
                        (now + LOCK_SECONDS, row["id"]),
                    )
                    logger.warning(
                        "Locked account %s for %s seconds", username, LOCK_SECONDS
                    )
                else:
                    db.execute(
                        "UPDATE users SET failed_attempts = ? WHERE id = ?",
                        (attempts, row["id"]),
                    )
            else:
                db.execute(
                    "UPDATE users SET failed_attempts = 0,"
                    " locked_until = NULL WHERE id = ?",
                    (row["id"],),
                )

    if failed is not None:
        if cause is not None:
            raise failed from cause
        raise failed

    assert row is not None
    return User(
        id=row["id"],
        username=row["username"],
        is_staff=bool(row["is_staff"]),
    )
