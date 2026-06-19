"""SQL queries backing the data tools.

Every function takes an open connection plus validated params and returns plain
JSON-serialisable data. Date params are ISO 'YYYY-MM-DD' strings; because the
column is ISO text, lexical BETWEEN is correct chronological comparison.

The region filter is optional everywhere it applies; passing None means "all".
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from .db import query, query_one

# Base join used by most aggregates: a line with its order context.
_LINE_JOIN = """
FROM order_lines l
JOIN orders o   ON o.id = l.order_id
JOIN regions r  ON r.id = o.region_id
JOIN products p ON p.id = l.product_id
"""


def _region_clause(region: str | None, params: list[Any]) -> str:
    """Append a region filter if requested; mutate params in place."""
    if region:
        params.append(region)
        return " AND r.name = ?"
    return ""


def _prev_period(date_from: str, date_to: str) -> tuple[str, str]:
    """The immediately-preceding window of equal length (inclusive)."""
    d0 = datetime.strptime(date_from, "%Y-%m-%d").date()
    d1 = datetime.strptime(date_to, "%Y-%m-%d").date()
    span = (d1 - d0).days
    prev_to = d0 - timedelta(days=1)
    prev_from = prev_to - timedelta(days=span)
    return prev_from.isoformat(), prev_to.isoformat()


def _delta(curr: float, prev: float) -> float | None:
    """Percent change vs previous period; None if no baseline."""
    if prev == 0:
        return None
    return round((curr - prev) / prev * 100, 1)


def _raw_summary(conn: sqlite3.Connection, date_from: str, date_to: str,
                 region: str | None) -> dict[str, Any]:
    params: list[Any] = [date_from, date_to]
    clause = _region_clause(region, params)
    row = query_one(conn, f"""
        SELECT
            COALESCE(SUM(l.line_total), 0)          AS revenue,
            COALESCE(SUM(l.qty), 0)                 AS units,
            COUNT(DISTINCT o.id)                    AS orders
        {_LINE_JOIN}
        WHERE o.order_date BETWEEN ? AND ?{clause}
    """, params)
    revenue = float(row.get("revenue") or 0)
    orders = int(row.get("orders") or 0)
    units = int(row.get("units") or 0)
    aov = round(revenue / orders, 2) if orders else 0.0
    return {"revenue": round(revenue, 2), "orders": orders, "units": units, "aov": aov}


def get_sales_summary(
    conn: sqlite3.Connection, date_from: str, date_to: str, region: str | None = None
) -> dict[str, Any]:
    """Headline KPIs plus period-over-period deltas."""
    curr = _raw_summary(conn, date_from, date_to, region)
    pf, pt = _prev_period(date_from, date_to)
    prev = _raw_summary(conn, pf, pt, region)
    return {
        **curr,
        "previous": prev,
        "deltas": {
            "revenue": _delta(curr["revenue"], prev["revenue"]),
            "orders": _delta(curr["orders"], prev["orders"]),
            "aov": _delta(curr["aov"], prev["aov"]),
            "units": _delta(curr["units"], prev["units"]),
        },
        "period": {"from": date_from, "to": date_to},
        "previous_period": {"from": pf, "to": pt},
    }


def sales_by_month(
    conn: sqlite3.Connection, date_from: str, date_to: str, region: str | None = None
) -> list[dict[str, Any]]:
    """Monthly revenue time series (line chart)."""
    params: list[Any] = [date_from, date_to]
    clause = _region_clause(region, params)
    return query(conn, f"""
        SELECT substr(o.order_date, 1, 7)        AS month,
               ROUND(SUM(l.line_total), 2)       AS revenue,
               COUNT(DISTINCT o.id)              AS orders
        {_LINE_JOIN}
        WHERE o.order_date BETWEEN ? AND ?{clause}
        GROUP BY month
        ORDER BY month
    """, params)


def sales_by_region(conn: sqlite3.Connection, date_from: str, date_to: str) -> list[dict[str, Any]]:
    """Revenue per region (bar chart). No region filter by design."""
    return query(conn, f"""
        SELECT r.name                       AS region,
               ROUND(SUM(l.line_total), 2)  AS revenue,
               COUNT(DISTINCT o.id)         AS orders
        {_LINE_JOIN}
        WHERE o.order_date BETWEEN ? AND ?
        GROUP BY r.name
        ORDER BY revenue DESC
    """, [date_from, date_to])


def top_products(
    conn: sqlite3.Connection, date_from: str, date_to: str,
    region: str | None = None, limit: int = 8
) -> list[dict[str, Any]]:
    """Ranked products by revenue."""
    params: list[Any] = [date_from, date_to]
    clause = _region_clause(region, params)
    params.append(int(limit))
    return query(conn, f"""
        SELECT p.name                       AS product,
               p.category                   AS category,
               ROUND(SUM(l.line_total), 2)  AS revenue,
               SUM(l.qty)                   AS units
        {_LINE_JOIN}
        WHERE o.order_date BETWEEN ? AND ?{clause}
        GROUP BY p.id
        ORDER BY revenue DESC
        LIMIT ?
    """, params)


def sales_by_rep(
    conn: sqlite3.Connection, date_from: str, date_to: str, region: str | None = None
) -> list[dict[str, Any]]:
    """Rep leaderboard."""
    params: list[Any] = [date_from, date_to]
    clause = _region_clause(region, params)
    return query(conn, f"""
        SELECT sr.name                      AS rep,
               r.name                       AS region,
               ROUND(SUM(l.line_total), 2)  AS revenue,
               COUNT(DISTINCT o.id)         AS orders
        {_LINE_JOIN}
        JOIN sales_reps sr ON sr.id = o.rep_id
        WHERE o.order_date BETWEEN ? AND ?{clause}
        GROUP BY sr.id
        ORDER BY revenue DESC
    """, params)


_ORDER_SORTS = {
    "date_desc": "o.order_date DESC, o.id DESC",
    "date_asc": "o.order_date ASC, o.id ASC",
    "total_desc": "total DESC",
    "total_asc": "total ASC",
}


def list_orders(
    conn: sqlite3.Connection, date_from: str, date_to: str,
    region: str | None = None, product: str | None = None,
    limit: int = 50, sort: str = "date_desc",
) -> list[dict[str, Any]]:
    """Order rows for the table (aggregated to order level)."""
    order_by = _ORDER_SORTS.get(sort, _ORDER_SORTS["date_desc"])
    params: list[Any] = [date_from, date_to]
    clause = _region_clause(region, params)

    product_clause = ""
    if product:
        # keep only orders containing the named product
        product_clause = """
          AND o.id IN (
            SELECT o2.id FROM orders o2
            JOIN order_lines l2 ON l2.order_id = o2.id
            JOIN products p2    ON p2.id = l2.product_id
            WHERE p2.name = ?
          )"""
        params.append(product)
    params.append(int(limit))

    return query(conn, f"""
        SELECT o.id                         AS order_id,
               o.order_date                 AS date,
               c.name                       AS customer,
               r.name                       AS region,
               sr.name                      AS rep,
               COUNT(l.id)                  AS lines,
               SUM(l.qty)                   AS units,
               ROUND(SUM(l.line_total), 2)  AS total
        FROM orders o
        JOIN regions r     ON r.id = o.region_id
        JOIN customers c   ON c.id = o.customer_id
        JOIN sales_reps sr ON sr.id = o.rep_id
        JOIN order_lines l ON l.order_id = o.id
        WHERE o.order_date BETWEEN ? AND ?{clause}{product_clause}
        GROUP BY o.id
        ORDER BY {order_by}
        LIMIT ?
    """, params)


def data_bounds(conn: sqlite3.Connection) -> dict[str, Any]:
    """Min/max order date in the DB — used to default the date range."""
    row = query_one(conn, "SELECT MIN(order_date) AS lo, MAX(order_date) AS hi FROM orders")
    return {"min": row.get("lo"), "max": row.get("hi")}


def region_names(conn: sqlite3.Connection) -> list[str]:
    rows = query(conn, "SELECT name FROM regions ORDER BY id")
    return [r["name"] for r in rows]
