"""Deterministic SQLite seed for the demo sales database.

Run via `uv run seed.py`. Re-running drops and rebuilds the DB from scratch,
so output is fully reproducible (fixed RNG seed). All knobs live in config.py.
"""

from __future__ import annotations

import math
import random
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from . import config as C

SCHEMA = """
CREATE TABLE regions (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE products (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    category   TEXT NOT NULL,
    unit_price REAL NOT NULL
);
CREATE TABLE sales_reps (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    region_id INTEGER NOT NULL REFERENCES regions(id)
);
CREATE TABLE customers (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    region_id INTEGER NOT NULL REFERENCES regions(id)
);
CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    order_date  TEXT NOT NULL,            -- ISO 'YYYY-MM-DD'
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    rep_id      INTEGER NOT NULL REFERENCES sales_reps(id),
    region_id   INTEGER NOT NULL REFERENCES regions(id)
);
CREATE TABLE order_lines (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty        INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    line_total REAL NOT NULL
);
CREATE INDEX idx_orders_date   ON orders(order_date);
CREATE INDEX idx_orders_region ON orders(region_id);
CREATE INDEX idx_lines_order   ON order_lines(order_id);
CREATE INDEX idx_lines_product ON order_lines(product_id);
"""

# A small pool of believable B2B customer name fragments.
_PREFIX = ["Nimbus", "Vertex", "Helios", "Aster", "Quanta", "Lumen", "Northwind",
           "Cobalt", "Meridian", "Atlas", "Orbit", "Cedar", "Pelican", "Granite",
           "Solace", "Brightline", "Harbor", "Ridge", "Falcon", "Delta"]
_SUFFIX = ["Systems", "Labs", "Group", "Holdings", "Industries", "Logistics",
           "Retail", "Networks", "Capital", "Foods", "Health", "Media"]
_FIRST = ["Ava", "Liam", "Noah", "Mia", "Yuki", "Omar", "Sofia", "Lukas", "Aisha",
          "Chen", "Marta", "Diego", "Ingrid", "Tariq", "Hana", "Pavel", "Zoe", "Kofi"]
_LAST = ["Okafor", "Nguyen", "Müller", "Santos", "Tanaka", "Haddad", "Kowalski",
         "Rossi", "Andersson", "Pereira", "Singh", "Ferreira", "Novak", "Reyes"]


def _month_index(d: date) -> float:
    """Continuous month position for seasonality (1.0 .. 12.999)."""
    return d.month + (d.day - 1) / 31.0


def _seasonal(d: date, peak_month: int) -> float:
    """Cosine seasonality peaking at `peak_month`, range ~[0.55, 1.45]."""
    phase = (_month_index(d) - peak_month) / 12.0 * 2 * math.pi
    return 1.0 + 0.45 * math.cos(phase)


def _weekday_factor(d: date) -> float:
    wd = d.weekday()  # Mon=0 .. Sun=6
    return [1.15, 1.2, 1.1, 1.05, 0.9, 0.45, 0.3][wd]


def _build_static(
    rng: random.Random,
) -> tuple[
    list[dict[str, Any]],
    dict[int, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Return (regions, region_meta, reps, customers, products) as lists of dict rows."""
    regions: list[dict[str, Any]] = [
        {"id": i + 1, "name": r["name"]} for i, r in enumerate(C.REGIONS)
    ]
    region_meta: dict[int, Any] = {i + 1: C.REGIONS[i] for i in range(len(C.REGIONS))}

    reps: list[dict[str, Any]] = []
    rid = 1
    for reg in regions:
        for _ in range(C.REPS_PER_REGION):
            name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
            reps.append({"id": rid, "name": name, "region_id": reg["id"]})
            rid += 1

    # Distribute customers across regions by weight.
    weights: list[Any] = [region_meta[r["id"]]["weight"] for r in regions]
    customers: list[dict[str, Any]] = []
    for cid in range(1, C.N_CUSTOMERS + 1):
        reg = rng.choices(regions, weights=weights, k=1)[0]
        name = f"{rng.choice(_PREFIX)} {rng.choice(_SUFFIX)}"
        customers.append({"id": cid, "name": name, "region_id": reg["id"]})

    products: list[dict[str, Any]] = []
    pid = 1
    for category, names in C.PRODUCT_CATALOGUE.items():
        lo, hi = C.CATEGORY_PRICE_BANDS[category]
        for n in names:
            price = round(rng.uniform(lo, hi), -1)  # round to nearest 10
            products.append({"id": pid, "name": n, "category": category,
                             "unit_price": price})
            pid += 1

    return regions, region_meta, reps, customers, products


def generate(conn: sqlite3.Connection) -> dict[str, Any]:
    """Populate the schema; return a small summary dict."""
    rng = random.Random(C.SEED)
    regions, region_meta, reps, customers, products = _build_static(rng)

    conn.executemany("INSERT INTO regions(id,name) VALUES (:id,:name)", regions)
    conn.executemany(
        "INSERT INTO sales_reps(id,name,region_id) VALUES (:id,:name,:region_id)", reps)
    conn.executemany(
        "INSERT INTO customers(id,name,region_id) VALUES (:id,:name,:region_id)", customers)
    conn.executemany(
        "INSERT INTO products(id,name,category,unit_price) "
        "VALUES (:id,:name,:category,:unit_price)", products)

    reps_by_region: dict[int, list[dict[str, Any]]] = {}
    custs_by_region: dict[int, list[dict[str, Any]]] = {}
    for r in reps:
        reps_by_region.setdefault(r["region_id"], []).append(r)
    for c in customers:
        custs_by_region.setdefault(c["region_id"], []).append(c)

    start = datetime.strptime(C.START_DATE, "%Y-%m-%d").date()
    # MONTHS months ≈ that many * ~30.44 days; iterate to month boundary.
    end = start
    for _ in range(C.MONTHS):
        # advance one month
        y, m = end.year, end.month + 1
        if m > 12:
            y, m = y + 1, 1
        end = date(y, m, 1)
    total_days = (end - start).days

    region_ids = [r["id"] for r in regions]

    orders_rows: list[tuple[int, str, int, int, int]] = []
    line_rows: list[tuple[int, int, int, int, float, float]] = []
    order_id = 0
    line_id = 0

    for offset in range(total_days):
        d = start + timedelta(days=offset)
        growth = (1 + C.ANNUAL_GROWTH) ** (offset / 365.0)
        base = (C.BASE_ORDERS_PER_DAY * growth * _weekday_factor(d)
                * rng.uniform(0.8, 1.2))
        n_orders = max(0, int(round(base)))

        for _ in range(n_orders):
            # Region choice weighted by base weight * regional seasonality today.
            w = [region_meta[rid]["weight"] * _seasonal(d, region_meta[rid]["peak_month"])
                 for rid in region_ids]
            reg_id = rng.choices(region_ids, weights=w, k=1)[0]
            rep = rng.choice(reps_by_region[reg_id])
            cust = rng.choice(custs_by_region[reg_id])

            order_id += 1
            orders_rows.append((order_id, d.isoformat(), cust["id"], rep["id"], reg_id))

            n_lines = rng.randint(*C.LINES_PER_ORDER)
            chosen = rng.sample(products, k=min(n_lines, len(products)))
            for prod in chosen:
                qty = rng.randint(*C.UNITS_PER_LINE)
                total = round(qty * prod["unit_price"], 2)
                line_id += 1
                line_rows.append(
                    (line_id, order_id, prod["id"], qty, prod["unit_price"], total))

    conn.executemany(
        "INSERT INTO orders(id,order_date,customer_id,rep_id,region_id) "
        "VALUES (?,?,?,?,?)", orders_rows)
    conn.executemany(
        "INSERT INTO order_lines(id,order_id,product_id,qty,unit_price,line_total) "
        "VALUES (?,?,?,?,?,?)", line_rows)
    conn.commit()

    return {
        "regions": len(regions),
        "reps": len(reps),
        "customers": len(customers),
        "products": len(products),
        "orders": len(orders_rows),
        "order_lines": len(line_rows),
        "date_from": start.isoformat(),
        "date_to": (end - timedelta(days=1)).isoformat(),
    }


def main() -> None:
    db_path = C.resolve_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        summary = generate(conn)
    finally:
        conn.close()

    print(f"Seeded {db_path}")
    for k, v in summary.items():
        print(f"  {k:12} {v}")


if __name__ == "__main__":
    main()
