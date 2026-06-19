import sqlite3
from pathlib import Path

import pytest

from sales_dashboard.db import connect


def _make_db(path: Path) -> None:
    src = sqlite3.connect(path)
    try:
        src.executescript("CREATE TABLE t(a); INSERT INTO t VALUES (5);")
        src.commit()
    finally:
        src.close()


def test_connect_uses_explicit_path(tmp_path):
    db = tmp_path / "x.db"
    _make_db(db)
    with connect(db) as conn:
        assert conn.execute("SELECT a FROM t").fetchone()[0] == 5


def test_connect_missing_db_raises_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="seed"):
        connect(tmp_path / "nope.db")


def test_connect_rows_are_mapping(tmp_path):
    db = tmp_path / "y.db"
    _make_db(db)
    with connect(db) as conn:
        row = conn.execute("SELECT a FROM t").fetchone()
        assert dict(row) == {"a": 5}
