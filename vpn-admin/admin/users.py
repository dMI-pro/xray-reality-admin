import sqlite3
from datetime import datetime, timezone
from typing import Optional

from admin.config import DB_PATH, ensure_data_dir


def _connect() -> sqlite3.Connection:
    ensure_data_dir()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                uuid TEXT NOT NULL UNIQUE,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                note TEXT DEFAULT ''
            )
            """
        )
        conn.commit()


def list_users(include_disabled: bool = True) -> list[dict]:
    query = "SELECT * FROM users"
    if not include_disabled:
        query += " WHERE enabled = 1"
    query += " ORDER BY created_at ASC"
    with _connect() as conn:
        rows = conn.execute(query).fetchall()
    return [dict(row) for row in rows]


def get_user(identifier: str) -> Optional[dict]:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM users
            WHERE lower(name) = lower(?) OR uuid = ?
            LIMIT 1
            """,
            (identifier, identifier),
        ).fetchone()
    return dict(row) if row else None


def add_user(name: str, uuid: str, note: str = "", enabled: bool = True) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO users (name, uuid, enabled, created_at, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name.strip(), uuid, 1 if enabled else 0, now, note.strip()),
        )
        conn.commit()
    user = get_user(name)
    assert user is not None
    return user


def set_enabled(identifier: str, enabled: bool) -> Optional[dict]:
    user = get_user(identifier)
    if not user:
        return None
    with _connect() as conn:
        conn.execute(
            "UPDATE users SET enabled = ? WHERE id = ?",
            (1 if enabled else 0, user["id"]),
        )
        conn.commit()
    return get_user(identifier)


def delete_user(identifier: str) -> bool:
    user = get_user(identifier)
    if not user:
        return False
    with _connect() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
        conn.commit()
    return True


def import_from_uuids(entries: list[tuple[str, str]]) -> int:
    imported = 0
    for name, uuid in entries:
        if get_user(uuid) or get_user(name):
            continue
        add_user(name, uuid, note="imported")
        imported += 1
    return imported
