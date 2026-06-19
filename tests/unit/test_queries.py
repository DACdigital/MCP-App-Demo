import pytest

from sales_dashboard import queries as Q
from sales_dashboard.db import connect


@pytest.fixture
def conn():
    with connect() as c:
        yield c


@pytest.fixture
def bounds(conn):
    return Q.data_bounds(conn)


def test_region_names(conn):
    assert Q.region_names(conn) == ["EMEA", "NA", "APAC"]


def test_summary_shape_and_aov(conn, bounds):
    s = Q.get_sales_summary(conn, bounds["min"], bounds["max"])
    assert set(s) >= {"revenue", "orders", "units", "aov", "deltas"}
    assert s["revenue"] > 0 and s["orders"] > 0
    assert s["aov"] == pytest.approx(round(s["revenue"] / s["orders"], 2), rel=1e-6)


def test_summary_empty_range_is_zero(conn):
    s = Q.get_sales_summary(conn, "1900-01-01", "1900-01-02")
    assert s["revenue"] == 0 and s["orders"] == 0 and s["aov"] == 0.0


def test_region_filter_narrows_revenue(conn, bounds):
    all_rev = Q.get_sales_summary(conn, bounds["min"], bounds["max"])["revenue"]
    emea = Q.get_sales_summary(conn, bounds["min"], bounds["max"], "EMEA")["revenue"]
    assert 0 < emea < all_rev


def test_sales_by_region_three_rows_desc(conn, bounds):
    rows = Q.sales_by_region(conn, bounds["min"], bounds["max"])
    assert {r["region"] for r in rows} == {"EMEA", "NA", "APAC"}
    revenues = [r["revenue"] for r in rows]
    assert revenues == sorted(revenues, reverse=True)


def test_sales_by_month_sorted_and_keyed(conn, bounds):
    rows = Q.sales_by_month(conn, bounds["min"], bounds["max"])
    months = [r["month"] for r in rows]
    assert months == sorted(months)
    assert all(len(m) == 7 and m[4] == "-" for m in months)


def test_top_products_respects_limit_and_order(conn, bounds):
    rows = Q.top_products(conn, bounds["min"], bounds["max"], limit=3)
    assert len(rows) == 3
    revs = [r["revenue"] for r in rows]
    assert revs == sorted(revs, reverse=True)


def test_list_orders_sorts(conn, bounds):
    asc = Q.list_orders(conn, bounds["min"], bounds["max"], sort="total_asc", limit=20)
    totals = [r["total"] for r in asc]
    assert totals == sorted(totals)


def test_list_orders_product_filter(conn, bounds):
    product = Q.top_products(conn, bounds["min"], bounds["max"], limit=1)[0]["product"]
    rows = Q.list_orders(conn, bounds["min"], bounds["max"], product=product, limit=500)
    assert rows  # at least one order contains it
    # every returned order must contain the product
    ids = ",".join(str(r["order_id"]) for r in rows)
    found = conn.execute(
        f"""SELECT COUNT(DISTINCT o.id) FROM orders o
            JOIN order_lines l ON l.order_id=o.id
            JOIN products p ON p.id=l.product_id
            WHERE p.name=? AND o.id IN ({ids})""",
        (product,),
    ).fetchone()[0]
    assert found == len(rows)


def test_prev_period_window_is_equal_length_and_adjacent():
    pf, pt = Q._prev_period("2025-02-01", "2025-02-28")  # 27-day span
    assert pt == "2025-01-31"
    assert pf == "2025-01-04"
