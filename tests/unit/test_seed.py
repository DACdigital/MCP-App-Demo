import random
import sqlite3
from datetime import date

from sales_dashboard import config as C
from sales_dashboard import seed
from sales_dashboard.db import connect
from sales_dashboard.seed import main as seed_main


def test_seed_writes_to_env_path(monkeypatch, tmp_path):
    target = tmp_path / "seeded.db"
    monkeypatch.setenv("MCP_DB_PATH", str(target))
    seed_main()
    assert target.exists()
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 0


def _dump_fresh_db() -> list[str]:
    conn = sqlite3.connect(":memory:")
    conn.executescript(seed.SCHEMA)
    seed.generate(conn)
    return list(conn.iterdump())


def test_seed_is_byte_deterministic():
    assert _dump_fresh_db() == _dump_fresh_db()


def test_generate_returns_expected_static_counts():
    conn = sqlite3.connect(":memory:")
    conn.executescript(seed.SCHEMA)
    summary = seed.generate(conn)
    assert summary["regions"] == len(C.REGIONS)
    assert summary["reps"] == C.REPS_PER_REGION * len(C.REGIONS)
    assert summary["customers"] == C.N_CUSTOMERS
    assert summary["products"] == sum(len(v) for v in C.PRODUCT_CATALOGUE.values())
    assert summary["orders"] > 0
    assert summary["order_lines"] >= summary["orders"]


def test_weekday_factor_weekend_lower_than_weekday():
    monday = date(2024, 7, 1)   # weekday() == 0
    sunday = date(2024, 7, 7)   # weekday() == 6
    assert seed._weekday_factor(monday) > seed._weekday_factor(sunday)


def test_seasonal_peaks_at_peak_month():
    at_peak = seed._seasonal(date(2024, 11, 15), peak_month=11)
    off_peak = seed._seasonal(date(2024, 5, 15), peak_month=11)
    assert at_peak > off_peak
    assert 0.5 < off_peak < at_peak < 1.5


def test_product_prices_within_category_bands():
    rng = random.Random(C.SEED)
    _, _, _, _, products = seed._build_static(rng)
    for p in products:
        lo, hi = C.CATEGORY_PRICE_BANDS[p["category"]]
        assert lo <= p["unit_price"] <= hi
