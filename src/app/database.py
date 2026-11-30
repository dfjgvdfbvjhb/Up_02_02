from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .config import DATABASE_PATH, ensure_directories


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    ensure_directories()
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()
    finally:
        connection.close()


def init_db() -> None:
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
            )
            """
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(files)")}
        if "stored_path" in columns:
            connection.execute("ALTER TABLE files RENAME TO files_legacy")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS files (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(username) ON DELETE RESTRICT,
                original_name TEXT NOT NULL,
                extension TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
                created_at TEXT NOT NULL
            )
            """
        )
        if "stored_path" in columns:
            connection.execute(
                """
                INSERT INTO files
                    (id, user_id, original_name, extension, mime_type, size_bytes, created_at)
                SELECT id, user_id, original_name, extension, mime_type, size_bytes, created_at
                FROM files_legacy
                """
            )
            connection.execute("DROP TABLE files_legacy")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_files_user_id ON files(user_id)")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at)"
        )


def create_user(username: str, password_hash: str) -> bool:
    try:
        with get_connection() as connection:
            connection.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, password_hash, datetime.now(timezone.utc).isoformat()),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def get_user(username: str) -> sqlite3.Row | None:
    with get_connection() as connection:
        return connection.execute(
            "SELECT username, password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()


def create_session(token: str, username: str, days: int = 7) -> None:
    now = datetime.now(timezone.utc)
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO sessions (token, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token, username, now.isoformat(), (now + timedelta(days=days)).isoformat()),
        )


def get_username_by_session(token: str) -> str | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT username FROM sessions WHERE token = ? AND expires_at > ?",
            (token, datetime.now(timezone.utc).isoformat()),
        ).fetchone()
        return row["username"] if row else None


def delete_session(token: str) -> None:
    with get_connection() as connection:
        connection.execute("DELETE FROM sessions WHERE token = ?", (token,))


def add_file(connection: sqlite3.Connection, record: dict) -> None:
    connection.execute(
        """
        INSERT INTO files (id, user_id, original_name, extension, mime_type, size_bytes,
                           created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["id"],
            record["user_id"],
            record["original_name"],
            record["extension"],
            record["mime_type"],
            record["size_bytes"],
            datetime.now(timezone.utc).isoformat(),
        ),
    )


def list_files(user_id: str) -> list[sqlite3.Row]:
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM files WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
        ).fetchall()


def get_file(file_id: str, user_id: str) -> sqlite3.Row | None:
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM files WHERE id = ? AND user_id = ?", (file_id, user_id)
        ).fetchone()


def usage_in_transaction(connection: sqlite3.Connection, user_id: str) -> int:
    row = connection.execute(
        "SELECT COALESCE(SUM(size_bytes), 0) AS total FROM files WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return int(row["total"])


def get_user_usage(user_id: str) -> int:
    with get_connection() as connection:
        return usage_in_transaction(connection, user_id)
