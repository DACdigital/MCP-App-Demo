"""SQLite connection helpers (stdlib only)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any

from .config import DB_PATH


def connect() -> sqlite3.Connection:
    """Open a read-tuned connection with dict-like rows.

    Raises a clear error if the DB hasn't been seeded yet.
    """
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Sales DB not found at {DB_PATH}. Run `uv run seed.py` first."
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def query(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> list[dict]:
    """Run a SELECT and return rows as a list of plain dicts."""
    cur = conn.execute(sql, tuple(params))
    return [dict(row) for row in cur.fetchall()]


def query_one(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> dict:
    """Run a SELECT expected to return a single row; returns {} if none."""
    rows = query(conn, sql, params)
    return rows[0] if rows else {}
