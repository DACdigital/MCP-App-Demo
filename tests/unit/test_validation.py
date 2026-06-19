import pytest

from sales_dashboard.db import connect
from sales_dashboard.server import _resolve_range, _valid_date, _valid_region


@pytest.fixture
def conn():
    with connect() as c:
        yield c


def test_valid_date_accepts_iso():
    assert _valid_date("2025-01-31", "date_from") == "2025-01-31"


@pytest.mark.parametrize("bad", ["2025-13-01", "01-01-2025", "nope", "20250101"])
def test_valid_date_rejects_junk(bad):
    with pytest.raises(ValueError, match="date_from"):
        _valid_date(bad, "date_from")


@pytest.mark.parametrize("blank", [None, "", "All", "all"])
def test_valid_region_blank_means_all(conn, blank):
    assert _valid_region(conn, blank) is None


def test_valid_region_known(conn):
    assert _valid_region(conn, "EMEA") == "EMEA"


def test_valid_region_unknown_raises(conn):
    with pytest.raises(ValueError, match="region"):
        _valid_region(conn, "Mars")


def test_resolve_range_fills_bounds(conn):
    df, dt = _resolve_range(conn, None, None)
    assert df < dt and len(df) == 10 and len(dt) == 10


def test_resolve_range_rejects_inverted(conn):
    with pytest.raises(ValueError, match="must be <="):
        _resolve_range(conn, "2025-02-01", "2025-01-01")
