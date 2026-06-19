"""SQLite connection helpers (stdlib only)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .config import resolve_db_path


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a read-tuned connection with dict-like rows.

    Uses ``db_path`` when given, else ``config.resolve_db_path()`` (which honours
    ``$MCP_DB_PATH``). Raises a clear error if the DB hasn't been seeded yet.
    """
    path = db_path or resolve_db_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Sales DB not found at {path}. Run `uv run mcp-apps seed` first."
        )
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def query(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    """Run a SELECT and return rows as a list of plain dicts."""
    cur = conn.execute(sql, tuple(params))
    return [dict(row) for row in cur.fetchall()]


def query_one(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> dict[str, Any]:
    """Run a SELECT expected to return a single row; returns {} if none."""
    rows = query(conn, sql, params)
    return rows[0] if rows else {}
