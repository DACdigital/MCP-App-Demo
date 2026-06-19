# MCP Apps Production Hardening — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the working sales-dashboard MCP App ship-ready — a deep TDD test suite, a one-command `mcp-apps serve` launcher that always opens a Cloudflare tunnel (failing fast if `cloudflared` is missing), and an OSS-quality README — without changing tool/data/UI behaviour.

**Architecture:** Refactor the data layer for an injectable DB path so tests run against a temp seeded SQLite DB; cover queries/seed/validation/UI-assembly with unit tests and every MCP tool + the `ui://` resource with in-memory `fastmcp.Client` integration tests (no network); add a stdlib-only `cli.py` whose pure helpers (URL parse, banner, port-wait) are unit-tested and whose process orchestration is tested with injected fakes.

**Tech Stack:** Python ≥3.11, `fastmcp[apps]`, stdlib `sqlite3`/`argparse`/`subprocess`/`socket`/`threading`; dev: `pytest`, `pytest-cov`, `pytest-asyncio`, `ruff`, `mypy`; `uv` for env/deps; `cloudflared` (external, runtime prerequisite for `serve`).

**Conventions for every commit:** append the trailer
`Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`
(shown via a second `-m` in each commit command). Work happens on branch
`feature/production-hardening` (already created).

---

## File Structure

**Create**
- `src/sales_dashboard/cli.py` — `mcp-apps` entrypoint: `seed` + `serve` (tunnel mandatory).
- `tests/conftest.py` — session temp-seeded DB + in-memory `Client` fixtures.
- `tests/unit/test_config.py`, `test_db.py`, `test_seed.py`, `test_queries.py`, `test_validation.py`, `test_ui_assembly.py`, `test_cli.py`.
- `tests/integration/test_tools.py`, `test_app_resource.py`.
- `LICENSE` — MIT © dac.digital.

**Modify**
- `pyproject.toml` — dev group, tool configs, console script, Python floor, license/authors.
- `src/sales_dashboard/config.py` — `resolve_db_path()`.
- `src/sales_dashboard/db.py` — `connect(db_path=None)`.
- `src/sales_dashboard/seed.py` — write to `resolve_db_path()`.
- `src/sales_dashboard/server.py` — `run()` overrides; validators take `conn`; one connection per tool; drop dead `Any`.
- `src/sales_dashboard/queries.py` — drop dead `date` import.
- `src/sales_dashboard/ui/dashboard.html` + `dashboard.css` — subtle footer.
- `README.md`, `DEMO.md` — rewrite.
- `.python-version` — `3.12`.

**Delete**
- `scripts/run_server.sh`, `scripts/tunnel_quick.sh`, `scripts/tunnel_named.sh`.
- `tests/smoke_client.py`.

---

## Task 1: Tooling & packaging (pyproject)

**Files:**
- Modify: `pyproject.toml`
- Modify: `.python-version`

- [ ] **Step 1: Rewrite `pyproject.toml`**

```toml
[project]
name = "mcp-apps"
version = "0.1.0"
description = "Interactive sales dashboard as an MCP App (SEP-1865) served by a local FastMCP server"
readme = "README.md"
requires-python = ">=3.11"
license = { text = "MIT" }
authors = [{ name = "dac.digital" }]
dependencies = [
    "fastmcp[apps]>=3.4.2",
]

[project.scripts]
mcp-apps = "sales_dashboard.cli:main"

[dependency-groups]
dev = [
    "pytest>=8",
    "pytest-cov>=5",
    "pytest-asyncio>=0.24",
    "ruff>=0.6",
    "mypy>=1.11",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/sales_dashboard"]

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM"]

[tool.mypy]
python_version = "3.11"
files = ["src/sales_dashboard"]
strict = true

[[tool.mypy.overrides]]
module = ["fastmcp.*"]
ignore_missing_imports = true

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

> Coverage is **not** in `addopts` on purpose: a baked-in `--cov-fail-under=90`
> makes every per-task subset run (Tasks 2–14 each run a single test file) fail
> the 90% gate even when the task's own tests pass. Coverage is enforced once, in
> the final gate (Task 19), via an explicit `--cov` invocation.

- [ ] **Step 2: Set the Python floor marker**

Write `.python-version`:

```
3.12
```

- [ ] **Step 3: Sync and verify the toolchain resolves**

Run: `uv sync && uv run ruff --version && uv run mypy --version && uv run pytest --version`
Expected: deps install; each tool prints a version (no errors). `pytest` may report "no tests ran" — that is fine here.

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml .python-version uv.lock
git commit -m "build: dev toolchain (pytest/ruff/mypy), console script, py3.11 floor" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 2: Injectable DB path — `config.resolve_db_path`

**Files:**
- Modify: `src/sales_dashboard/config.py`
- Test: `tests/unit/test_config.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_config.py
from pathlib import Path

from sales_dashboard import config


def test_resolve_db_path_defaults_to_config(monkeypatch):
    monkeypatch.delenv("MCP_DB_PATH", raising=False)
    assert config.resolve_db_path() == config.DB_PATH


def test_resolve_db_path_honours_env(monkeypatch, tmp_path):
    target = tmp_path / "custom.db"
    monkeypatch.setenv("MCP_DB_PATH", str(target))
    assert config.resolve_db_path() == target
    assert isinstance(config.resolve_db_path(), Path)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_config.py -v`
Expected: FAIL — `AttributeError: module 'sales_dashboard.config' has no attribute 'resolve_db_path'`.

- [ ] **Step 3: Implement**

In `src/sales_dashboard/config.py`, add `import os` near the top (after `from __future__ import annotations`), and append at the end of the file:

```python
def resolve_db_path() -> Path:
    """The DB path to use: ``$MCP_DB_PATH`` when set (tests/overrides), else the default."""
    env = os.environ.get("MCP_DB_PATH")
    return Path(env) if env else DB_PATH
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_config.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add src/sales_dashboard/config.py tests/unit/test_config.py
git commit -m "feat(config): resolve_db_path honours MCP_DB_PATH override" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: Injectable connection — `db.connect(db_path=None)`

**Files:**
- Modify: `src/sales_dashboard/db.py`
- Test: `tests/unit/test_db.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_db.py
import sqlite3

import pytest

from sales_dashboard.db import connect


def _make_db(path):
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_db.py -v`
Expected: FAIL — `connect()` currently takes no argument / ignores the path (`TypeError` or wrong DB).

- [ ] **Step 3: Implement**

Replace the body of `src/sales_dashboard/db.py` `connect` and its imports:

```python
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
```

Keep the existing `query` / `query_one` functions below unchanged.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_db.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add src/sales_dashboard/db.py tests/unit/test_db.py
git commit -m "feat(db): connect() accepts an explicit path; default via resolve_db_path" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: Seed writes to `resolve_db_path()`

**Files:**
- Modify: `src/sales_dashboard/seed.py:206-219` (the `main` function)
- Test: `tests/unit/test_seed.py` (one test now; more in Task 6)

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_seed.py
from sales_dashboard.db import connect
from sales_dashboard.seed import main as seed_main


def test_seed_writes_to_env_path(monkeypatch, tmp_path):
    target = tmp_path / "seeded.db"
    monkeypatch.setenv("MCP_DB_PATH", str(target))
    seed_main()
    assert target.exists()
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_seed.py -v`
Expected: FAIL — `seed_main()` writes to `config.DB_PATH`, so `target` does not exist.

- [ ] **Step 3: Implement**

Replace `main` in `src/sales_dashboard/seed.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_seed.py -v`
Expected: PASS (1 passed).

- [ ] **Step 5: Commit**

```bash
git add src/sales_dashboard/seed.py tests/unit/test_seed.py
git commit -m "feat(seed): write to resolve_db_path so tests can target a temp DB" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 5: Test fixtures — `conftest.py`

**Files:**
- Create: `tests/conftest.py`
- Test: `tests/unit/test_fixtures.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_fixtures.py
from sales_dashboard.db import connect


def test_seeded_db_fixture_has_data():
    # `seeded_db` is autouse+session — env is already pointed at a temp seeded DB.
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 100
        assert conn.execute("SELECT COUNT(*) FROM regions").fetchone()[0] == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_fixtures.py -v`
Expected: FAIL — no `conftest.py` yet, so `$MCP_DB_PATH` is unset and `connect()` raises `FileNotFoundError` (or points at an unseeded default).

- [ ] **Step 3: Implement**

```python
# tests/conftest.py
import os

import pytest
import pytest_asyncio
from fastmcp import Client


@pytest.fixture(scope="session", autouse=True)
def seeded_db(tmp_path_factory):
    """Seed one temp SQLite DB for the whole test session via $MCP_DB_PATH."""
    db_path = tmp_path_factory.mktemp("db") / "sales.db"
    os.environ["MCP_DB_PATH"] = str(db_path)
    from sales_dashboard.seed import main as seed_main

    seed_main()
    yield db_path
    os.environ.pop("MCP_DB_PATH", None)


@pytest_asyncio.fixture
async def client():
    """In-memory FastMCP client bound to the server object (no network)."""
    from sales_dashboard.server import mcp

    async with Client(mcp) as c:
        yield c
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_fixtures.py -v`
Expected: PASS (1 passed).

Note: `test_config.py` / `test_db.py` / `test_seed.py` set their own `MCP_DB_PATH` via `monkeypatch`, which transparently overrides the session env for the duration of those tests — they still pass. Confirm with `uv run pytest tests/unit -v`.

- [ ] **Step 5: Commit**

```bash
git add tests/conftest.py tests/unit/test_fixtures.py
git commit -m "test: session temp-seeded DB + in-memory client fixtures" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 6: Seed unit tests (determinism, counts, math, bands)

**Files:**
- Modify: `tests/unit/test_seed.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/unit/test_seed.py`:

```python
import sqlite3
from datetime import date

from sales_dashboard import config as C
from sales_dashboard import seed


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
    rng = __import__("random").Random(C.SEED)
    _, _, _, _, products = seed._build_static(rng)
    for p in products:
        lo, hi = C.CATEGORY_PRICE_BANDS[p["category"]]
        assert lo <= p["unit_price"] <= hi
```

- [ ] **Step 2: Run tests to verify behaviour**

Run: `uv run pytest tests/unit/test_seed.py -v`
Expected: PASS (these lock in existing seed behaviour; all pass). If `test_seed_is_byte_deterministic` fails, the seed has hidden nondeterminism — stop and investigate before continuing.

- [ ] **Step 3: Commit**

```bash
git add tests/unit/test_seed.py
git commit -m "test(seed): determinism, counts, seasonality/weekday math, price bands" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 7: Query unit tests

**Files:**
- Test: `tests/unit/test_queries.py`

- [ ] **Step 1: Write the tests**

```python
# tests/unit/test_queries.py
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
```

- [ ] **Step 2: Run tests**

Run: `uv run pytest tests/unit/test_queries.py -v`
Expected: PASS (all). These characterize current query behaviour against the seeded fixture DB.

- [ ] **Step 3: Commit**

```bash
git add tests/unit/test_queries.py
git commit -m "test(queries): shapes, region filter, sorts, product filter, prev-period" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 8: Server refactor — `run()` overrides, conn-passing validators, one connection per tool

**Files:**
- Modify: `src/sales_dashboard/server.py`
- Modify: `src/sales_dashboard/queries.py:13` (drop unused `date` import)
- Test: `tests/unit/test_validation.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_validation.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_validation.py -v`
Expected: FAIL — current `_valid_region(region)` / `_resolve_range(date_from, date_to)` take no `conn`, so `TypeError` (too many args).

- [ ] **Step 3: Implement the server refactor**

In `src/sales_dashboard/server.py`:

(a) Fix imports — add `sqlite3`; keep `Any` (now used in `dict[str, Any]` return
annotations). Type the visibility constants as `Literal` lists so they satisfy
`AppConfig`:

```python
import hashlib
import json
import sqlite3
from datetime import datetime
from typing import Annotated, Any, Literal
```

And replace `_BOTH = ["model", "app"]` with typed constants:

```python
_BOTH: list[Literal["app", "model"]] = ["model", "app"]
_MODEL_ONLY: list[Literal["app", "model"]] = ["model"]
```

Use `visibility=_MODEL_ONLY` in `open_sales_dashboard` (not the bare `["model"]`).
Annotate every tool's return as `dict[str, Any]` / `list[dict[str, Any]]`, and
`_dashboard_payload(conn: sqlite3.Connection, df: str, dt: str, region: str | None)
-> dict[str, Any]`. Wrap the long `list_orders` `product` parameter line so it
stays ≤100 cols (ruff E501), e.g. put the `Annotated[...]` on its own indented
line.

(b) Replace `_valid_region` and `_resolve_range` (keep `_valid_date` as-is):

```python
def _valid_region(conn: sqlite3.Connection, region: str | None) -> str | None:
    if region in (None, "", "All", "all"):
        return None
    allowed = Q.region_names(conn)
    if region not in allowed:
        raise ValueError(f"region must be one of {allowed} or omitted, got {region!r}")
    return region


def _resolve_range(conn: sqlite3.Connection, date_from: str | None,
                   date_to: str | None) -> tuple[str, str]:
    """Fall back to the full seeded range when a bound is omitted."""
    bounds = Q.data_bounds(conn)
    df = _valid_date(date_from, "date_from") if date_from else bounds["min"]
    dt = _valid_date(date_to, "date_to") if date_to else bounds["max"]
    if df > dt:
        raise ValueError(f"date_from ({df}) must be <= date_to ({dt})")
    return df, dt
```

(c) Replace the seven tool bodies + `open_sales_dashboard` so each opens exactly one connection (note `sales_by_region` has no region param):

```python
@mcp.tool(app=AppConfig(visibility=_BOTH))
def get_sales_summary(date_from: DateFrom = None, date_to: DateTo = None,
                      region: Region = None) -> dict:
    """Headline KPIs (revenue, orders, AOV, units) with period-over-period deltas."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.get_sales_summary(conn, df, dt, region)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def sales_by_month(date_from: DateFrom = None, date_to: DateTo = None,
                   region: Region = None) -> list[dict]:
    """Monthly revenue time series for the line chart."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.sales_by_month(conn, df, dt, region)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def sales_by_region(date_from: DateFrom = None, date_to: DateTo = None) -> list[dict]:
    """Revenue per region for the bar chart."""
    with connect() as conn:
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.sales_by_region(conn, df, dt)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def top_products(date_from: DateFrom = None, date_to: DateTo = None,
                 region: Region = None,
                 limit: Annotated[int, Field(default=8, ge=1, le=50)] = 8) -> list[dict]:
    """Top products ranked by revenue."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.top_products(conn, df, dt, region, limit)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def sales_by_rep(date_from: DateFrom = None, date_to: DateTo = None,
                 region: Region = None) -> list[dict]:
    """Sales-rep leaderboard by revenue."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.sales_by_rep(conn, df, dt, region)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def list_orders(date_from: DateFrom = None, date_to: DateTo = None,
                region: Region = None,
                product: Annotated[str | None, Field(default=None, description="exact product name filter")] = None,
                limit: Annotated[int, Field(default=50, ge=1, le=500)] = 50,
                sort: Literal["date_desc", "date_asc", "total_desc", "total_asc"] = "date_desc",
                ) -> list[dict]:
    """Order rows for the orders table."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.list_orders(conn, df, dt, region, product, limit, sort)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def get_dashboard_data(date_from: DateFrom = None, date_to: DateTo = None,
                       region: Region = None) -> dict:
    """Bundle of every dashboard widget's data for one filter selection.

    This is what the dashboard calls when a filter changes — one round-trip
    refreshes KPIs, both charts, the product/rep panels, and the orders table.
    """
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return _dashboard_payload(conn, df, dt, region)
```

And `open_sales_dashboard`:

```python
@mcp.tool(app=AppConfig(resource_uri=DASHBOARD_URI, visibility=["model"]))
def open_sales_dashboard(date_from: DateFrom = None, date_to: DateTo = None,
                         region: Region = None) -> dict:
    """Open the interactive sales dashboard inline.

    Renders KPI cards, revenue-by-month and revenue-by-region charts, a
    top-products panel, a rep leaderboard, and a searchable orders table.
    The user can then change the date range or region right inside the app.
    """
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        payload = _dashboard_payload(conn, df, dt, region)
    return {"status": "Dashboard opened.", "applied_filters": payload["filters"],
            "data": payload}
```

(d) Replace `run()` to accept explicit overrides (so the CLI can pass parsed flags; env still works for `uv run server.py`):

```python
def run(host: str | None = None, port: int | None = None,
        path: str | None = None, stateless: bool | None = None) -> None:
    import os

    host = host or os.environ.get("MCP_HOST", C.SERVER_HOST)
    port = port if port is not None else int(os.environ.get("MCP_PORT", C.SERVER_PORT))
    path = path or os.environ.get("MCP_PATH", C.SERVER_PATH)
    # IMPORTANT: keep STATEFUL HTTP. claude.ai's MCP client opens a GET SSE
    # stream (server→client channel); stateless mode serves only POST/DELETE and
    # returns 405 on that GET, which breaks the connector. Stateful is required.
    # Trade-off: a server restart invalidates the in-memory session, so you must
    # RECONNECT the connector after restarting (see README troubleshooting).
    # MCP_STATELESS=1 forces stateless (do NOT use with claude.ai).
    if stateless is None:
        stateless = os.environ.get("MCP_STATELESS", "0") in ("1", "true", "True")
    mcp.run(transport="http", host=host, port=port, path=path,
            stateless_http=stateless)
```

(e) In `src/sales_dashboard/queries.py:13`, drop the unused `date`:

```python
from datetime import datetime, timedelta
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_validation.py tests/unit/test_queries.py -v`
Expected: PASS (validation + queries all green).

- [ ] **Step 5: Lint/type-check — all of `src` must now be clean**

By this point the legacy data modules (`db.py`, `seed.py`, `queries.py`) are
already typed, so finishing `server.py` makes the whole package pass.

Run: `uv run ruff check . && uv run mypy src`
Expected: **no errors** from either (mypy reports 0 over `src`; ruff clean over
`src` + `tests`). If anything remains, fix it inline (proper annotations / line
wraps — never weaken the config) and re-run until clean.

- [ ] **Step 6: Commit**

```bash
git add src/sales_dashboard/server.py src/sales_dashboard/queries.py tests/unit/test_validation.py
git commit -m "refactor(server): one connection per tool; validators take conn; run() overrides" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 9: UI-assembly unit tests

**Files:**
- Test: `tests/unit/test_ui_assembly.py`

- [ ] **Step 1: Write the tests**

```python
# tests/unit/test_ui_assembly.py
import shutil

from sales_dashboard import config as C
from sales_dashboard import server


def test_build_html_substitutes_all_markers():
    html = server.build_dashboard_html()
    assert "/*__" not in html          # no leftover template markers
    assert "window.__CONFIG__ =" in html
    assert "window.__INITIAL__ =" in html
    assert "<title>Sales Dashboard</title>" in html


def test_ui_version_is_stable_and_busts_on_change(monkeypatch, tmp_path):
    # Copy the real UI assets into a temp dir and point _ui_version at it.
    dst = tmp_path / "ui"
    shutil.copytree(C.UI_DIR, dst)
    monkeypatch.setattr(server.C, "UI_DIR", dst)

    v1 = server._ui_version()
    assert server._ui_version() == v1          # stable for identical bytes

    (dst / "app.js").write_text((dst / "app.js").read_text() + "\n// tweak\n")
    assert server._ui_version() != v1          # busts when an asset changes
```

- [ ] **Step 2: Run tests**

Run: `uv run pytest tests/unit/test_ui_assembly.py -v`
Expected: PASS (2 passed). (`build_dashboard_html` reads the seeded fixture DB via the autouse fixture.)

- [ ] **Step 3: Commit**

```bash
git add tests/unit/test_ui_assembly.py
git commit -m "test(ui): marker substitution + content-hash cache-busting" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 10: Integration tests — tools (in-memory client)

**Files:**
- Test: `tests/integration/test_tools.py`

- [ ] **Step 1: Write the tests**

```python
# tests/integration/test_tools.py
EXPECTED_TOOLS = {
    "get_sales_summary", "sales_by_month", "sales_by_region", "top_products",
    "sales_by_rep", "list_orders", "get_dashboard_data", "open_sales_dashboard",
}


async def test_lists_all_expected_tools(client):
    names = {t.name for t in await client.list_tools()}
    assert EXPECTED_TOOLS <= names


async def test_get_dashboard_data_bundles_every_widget(client):
    dash = (await client.call_tool("get_dashboard_data", {})).structured_content
    for key in ("filters", "summary", "by_month", "by_region", "top_products", "by_rep", "orders"):
        assert key in dash, key


async def test_summary_returns_revenue_and_deltas(client):
    s = (await client.call_tool("get_sales_summary", {})).structured_content
    assert "revenue" in s and "deltas" in s
    assert s["revenue"] > 0


async def test_sales_by_region_returns_three_regions(client):
    # list-returning tools are wrapped by fastmcp as {"result": [...]}
    rows = (await client.call_tool("sales_by_region", {})).structured_content["result"]
    assert {r["region"] for r in rows} == {"EMEA", "NA", "APAC"}


async def test_region_filter_applies_and_narrows(client):
    all_ = (await client.call_tool("get_dashboard_data", {})).structured_content
    emea = (await client.call_tool("get_dashboard_data", {"region": "EMEA"})).structured_content
    assert emea["filters"]["region"] == "EMEA"
    assert 0 < emea["summary"]["revenue"] < all_["summary"]["revenue"]


async def test_open_dashboard_returns_applied_filters_and_data(client):
    res = (await client.call_tool("open_sales_dashboard", {"region": "NA"})).structured_content
    assert res["applied_filters"]["region"] == "NA"
    assert res["data"]["summary"]["revenue"] > 0
```

- [ ] **Step 2: Run tests**

Run: `uv run pytest tests/integration/test_tools.py -v`
Expected: PASS (6 passed) — driven entirely in-memory, no server process.

- [ ] **Step 3: Commit**

```bash
git add tests/integration/test_tools.py
git commit -m "test(integration): every tool via in-memory FastMCP client" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 11: Integration tests — app resource & linkage

**Files:**
- Test: `tests/integration/test_app_resource.py`

- [ ] **Step 1: Write the tests**

```python
# tests/integration/test_app_resource.py
from fastmcp.apps import UI_MIME_TYPE

from sales_dashboard.server import DASHBOARD_URI


def _meta_of(obj):
    return getattr(obj, "meta", None) or getattr(obj, "_meta", None) or {}


async def test_ui_resource_registered_with_app_mimetype(client):
    resources = {str(r.uri): r for r in await client.list_resources()}
    assert DASHBOARD_URI in resources
    assert resources[DASHBOARD_URI].mimeType == UI_MIME_TYPE


async def test_open_tool_links_the_ui_resource(client):
    tools = {t.name: t for t in await client.list_tools()}
    ui_meta = (_meta_of(tools["open_sales_dashboard"]) or {}).get("ui", {})
    assert ui_meta.get("resourceUri") == DASHBOARD_URI


async def test_resource_html_is_fully_assembled(client):
    read = await client.read_resource(DASHBOARD_URI)
    html = read[0].text
    assert "/*__" not in html
    assert "window.__INITIAL__ =" in html
```

- [ ] **Step 2: Run tests**

Run: `uv run pytest tests/integration/test_app_resource.py -v`
Expected: PASS (3 passed).

- [ ] **Step 3: Commit**

```bash
git add tests/integration/test_app_resource.py
git commit -m "test(integration): ui:// mimeType, _meta.ui linkage, assembled HTML" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 12: CLI pure helpers

**Files:**
- Create: `src/sales_dashboard/cli.py`
- Test: `tests/unit/test_cli.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_cli.py
import socket

import pytest

from sales_dashboard import cli


@pytest.mark.parametrize("line,expected", [
    ("2024 INF |  https://blue-cat-12.trycloudflare.com  |", "https://blue-cat-12.trycloudflare.com"),
    ("no url here", None),
    ("https://a.trycloudflare.com and https://b.trycloudflare.com", "https://a.trycloudflare.com"),
])
def test_parse_tunnel_url(line, expected):
    assert cli.parse_tunnel_url(line) == expected


@pytest.mark.parametrize("public,path,expected", [
    ("https://x.trycloudflare.com", "/mcp", "https://x.trycloudflare.com/mcp"),
    ("https://x.trycloudflare.com/", "/mcp", "https://x.trycloudflare.com/mcp"),
    ("https://x.trycloudflare.com", "mcp", "https://x.trycloudflare.com/mcp"),
])
def test_build_connector_url(public, path, expected):
    assert cli.build_connector_url(public, path) == expected


def test_format_banner_contains_url():
    banner = cli.format_banner("https://x.trycloudflare.com/mcp")
    assert "https://x.trycloudflare.com/mcp" in banner
    assert "CONNECTOR URL" in banner


def test_wait_for_port_true_when_listening():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]
    try:
        assert cli.wait_for_port("127.0.0.1", port, timeout=1.0) is True
    finally:
        srv.close()


def test_wait_for_port_false_on_timeout():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listening on `port` now
    assert cli.wait_for_port("127.0.0.1", port, timeout=0.3) is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'sales_dashboard.cli'`.

- [ ] **Step 3: Implement the helpers**

```python
# src/sales_dashboard/cli.py
"""`mcp-apps` command line: seed the database, or serve it over a Cloudflare tunnel.

`serve` ALWAYS opens a tunnel — the server is meant to be reachable by Claude over
HTTPS, not purely local. It fails fast if `cloudflared` is not installed.
"""

from __future__ import annotations

import argparse
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable

from . import config as C

_TRYCF = re.compile(r"https://[a-z0-9][a-z0-9.-]*\.trycloudflare\.com")


def parse_tunnel_url(line: str) -> str | None:
    """Extract a `*.trycloudflare.com` URL from a cloudflared log line, if present."""
    m = _TRYCF.search(line)
    return m.group(0) if m else None


def build_connector_url(public_url: str, path: str) -> str:
    """Join a public base URL and the MCP path with exactly one slash."""
    if not path.startswith("/"):
        path = "/" + path
    return public_url.rstrip("/") + path


def format_banner(connector_url: str) -> str:
    """The boxed 'paste this into Claude' banner."""
    bar = "=" * 66
    return (
        f"\n{bar}\n"
        f"  CONNECTOR URL — paste into Claude → Add custom connector:\n"
        f"      {connector_url}\n"
        f"{bar}\n"
    )


def wait_for_port(host: str, port: int, timeout: float = 10.0,
                  interval: float = 0.1) -> bool:
    """Poll a TCP port until it accepts a connection or ``timeout`` elapses."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(interval)
            if s.connect_ex((host, port)) == 0:
                return True
        time.sleep(interval)
    return False
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_cli.py -v`
Expected: PASS (helpers green).

- [ ] **Step 5: Commit**

```bash
git add src/sales_dashboard/cli.py tests/unit/test_cli.py
git commit -m "feat(cli): pure helpers — parse url, connector url, banner, wait_for_port" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 13: CLI — `require_cloudflared` + `announce_tunnel`

**Files:**
- Modify: `src/sales_dashboard/cli.py` (append)
- Modify: `tests/unit/test_cli.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/unit/test_cli.py`:

```python
class FakeProc:
    """Stand-in for subprocess.Popen with a finite, iterable stdout."""

    def __init__(self, lines):
        self.stdout = iter(lines)
        self.pid = 999_999_999
        self.terminated = False
        self.killed = False
        self._alive = True

    def terminate(self):
        self.terminated = True
        self._alive = False

    def kill(self):
        self.killed = True
        self._alive = False

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return None if self._alive else 0


def test_require_cloudflared_returns_path_when_present():
    assert cli.require_cloudflared(which=lambda _: "/usr/bin/cloudflared") == "/usr/bin/cloudflared"


def test_require_cloudflared_exits_when_absent(capsys):
    with pytest.raises(SystemExit) as e:
        cli.require_cloudflared(which=lambda _: None)
    assert e.value.code == 2
    assert "cloudflared" in capsys.readouterr().err


def test_announce_tunnel_prints_banner_and_returns_url():
    lines = ["booting\n", "INF | https://red-fox-9.trycloudflare.com |\n", "ready\n"]
    out = []
    url = cli.announce_tunnel(FakeProc(lines), "/mcp", out=out.append)
    assert url == "https://red-fox-9.trycloudflare.com/mcp"
    assert any("CONNECTOR URL" in line for line in out)


def test_announce_tunnel_warns_when_no_url():
    out = []
    url = cli.announce_tunnel(FakeProc(["nothing\n", "useful\n"]), "/mcp", out=out.append)
    assert url is None
    assert any("not detected" in line for line in out)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cli.py -k "require_cloudflared or announce" -v`
Expected: FAIL — `AttributeError: module 'sales_dashboard.cli' has no attribute 'require_cloudflared'`.

- [ ] **Step 3: Implement**

Append to `src/sales_dashboard/cli.py`:

```python
def require_cloudflared(which: Callable[[str], str | None] = shutil.which) -> str:
    """Return the cloudflared path, or print an install hint and exit non-zero."""
    path = which("cloudflared")
    if path is None:
        sys.stderr.write(
            "error: 'cloudflared' was not found on PATH.\n"
            "The dashboard is served over a Cloudflare tunnel, so cloudflared is required.\n"
            "Install it: "
            "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/\n"
            "  macOS:  brew install cloudflared\n"
        )
        raise SystemExit(2)
    return path


def announce_tunnel(proc: subprocess.Popen[str], path: str, *,
                    out: Callable[[str], None] = print,
                    parse: Callable[[str], str | None] = parse_tunnel_url) -> str | None:
    """Stream cloudflared output, print the connector banner on the first URL, drain to EOF."""
    connector: str | None = None
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip("\n")
        out(line)
        if connector is None:
            url = parse(line)
            if url:
                connector = build_connector_url(url, path)
                out(format_banner(connector))
    if connector is None:
        out("warning: tunnel URL not detected from cloudflared output")
    return connector
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_cli.py -k "require_cloudflared or announce" -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sales_dashboard/cli.py tests/unit/test_cli.py
git commit -m "feat(cli): require_cloudflared (fail fast) + announce_tunnel" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 14: CLI — `serve`, process glue, and `main`

**Files:**
- Modify: `src/sales_dashboard/cli.py` (append)
- Modify: `tests/unit/test_cli.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/unit/test_cli.py`:

```python
def test_serve_aborts_without_cloudflared():
    calls = {"spawn": 0, "run": 0}

    def boom():
        raise SystemExit(2)

    with pytest.raises(SystemExit):
        cli.serve(
            require=boom,
            spawn_tunnel=lambda *a, **k: calls.__setitem__("spawn", calls["spawn"] + 1) or FakeProc([]),
            run_server=lambda *a, **k: calls.__setitem__("run", calls["run"] + 1),
        )
    assert calls == {"spawn": 0, "run": 0}


def test_serve_quick_tunnel_runs_then_tears_down():
    proc = FakeProc(["INF | https://x-y-1.trycloudflare.com |\n"])
    rec = {}
    cli.serve(
        host="0.0.0.0", port=8000, path="/mcp",
        require=lambda: "cloudflared",
        spawn_tunnel=lambda *a, **k: proc,
        run_server=lambda h, p, pa, st: rec.update(args=(h, p, pa, st)),
        out=lambda *_: None,
    )
    assert rec["args"] == ("0.0.0.0", 8000, "/mcp", False)
    assert proc.terminated is True


def test_serve_named_prints_stable_banner():
    out = []
    cli.serve(
        named="mcp-demo.example.com", path="/mcp",
        require=lambda: "cloudflared",
        spawn_tunnel=lambda *a, **k: FakeProc([]),
        run_server=lambda *a, **k: None,
        out=out.append,
    )
    assert any("https://mcp-demo.example.com/mcp" in str(o) for o in out)


def test_serve_tears_down_on_keyboard_interrupt():
    proc = FakeProc(["INF | https://a-b-2.trycloudflare.com |\n"])

    def interrupt(*a, **k):
        raise KeyboardInterrupt

    cli.serve(
        require=lambda: "cloudflared",
        spawn_tunnel=lambda *a, **k: proc,
        run_server=interrupt,
        out=lambda *_: None,
    )
    assert proc.terminated is True


def test_main_seed_invokes_seed(monkeypatch):
    called = {"seed": 0}
    monkeypatch.setattr("sales_dashboard.seed.main", lambda: called.__setitem__("seed", 1))
    assert cli.main(["seed"]) == 0
    assert called["seed"] == 1


def test_main_serve_passes_flags(monkeypatch):
    captured = {}
    monkeypatch.setattr(cli, "serve", lambda **kw: captured.update(kw))
    cli.main(["serve", "--named", "h.example.com", "--port", "9001"])
    assert captured["named"] == "h.example.com"
    assert captured["port"] == 9001
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cli.py -k "serve or main" -v`
Expected: FAIL — `serve` / `main` not defined yet.

- [ ] **Step 3: Implement**

Append to `src/sales_dashboard/cli.py`:

```python
def _spawn_cloudflared(port: int, *, named: str | None,
                       tunnel_name: str) -> subprocess.Popen[str]:  # pragma: no cover
    """Launch cloudflared; quick tunnel by default, named tunnel when `named` is set."""
    target = f"http://localhost:{port}"
    if named:
        argv = ["cloudflared", "tunnel", "run", "--url", target, tunnel_name]
    else:
        argv = ["cloudflared", "tunnel", "--url", target]
    return subprocess.Popen(
        argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, start_new_session=True,
    )


def _run_server(host: str, port: int, path: str, stateless: bool) -> None:  # pragma: no cover
    from .server import run as run_server
    run_server(host=host, port=port, path=path, stateless=stateless)


def _terminate(proc: subprocess.Popen[str] | None, grace: float = 5.0) -> None:
    """Stop cloudflared. start_new_session isolates it from terminal Ctrl-C, so we
    must terminate it explicitly here."""
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=grace)
    except Exception:  # pragma: no cover - timeout path
        proc.kill()


def serve(*, named: str | None = None, tunnel_name: str = "mcp-demo",
          host: str | None = None, port: int | None = None, path: str | None = None,
          stateless: bool = False,
          require: Callable[[], str] = require_cloudflared,
          spawn_tunnel: Callable[..., subprocess.Popen[str]] = _spawn_cloudflared,
          run_server: Callable[[str, int, str, bool], None] = _run_server,
          out: Callable[[str], None] = print) -> None:
    """Run the server AND a Cloudflare tunnel; tear both down on exit."""
    host = host or C.SERVER_HOST
    port = port if port is not None else C.SERVER_PORT
    path = path or C.SERVER_PATH

    require()  # fail fast if cloudflared is missing (server never starts)

    holder: dict[str, subprocess.Popen[str] | None] = {"proc": None}

    def tunnel_worker() -> None:
        proc = spawn_tunnel(port, named=named, tunnel_name=tunnel_name)
        holder["proc"] = proc
        if named:
            out(format_banner(build_connector_url(f"https://{named}", path)))
            assert proc.stdout is not None
            for raw in proc.stdout:  # just echo/drain; URL is already known
                out(raw.rstrip("\n"))
        else:
            out(f"Opening Cloudflare quick tunnel to http://localhost:{port} …")
            announce_tunnel(proc, path, out=out)

    worker = threading.Thread(target=tunnel_worker, daemon=True)
    worker.start()
    try:
        run_server(host, port, path, stateless)
    except KeyboardInterrupt:
        out("\nShutting down …")
    finally:
        worker.join(timeout=5)
        _terminate(holder["proc"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mcp-apps",
        description="Seed the sales DB, or serve the dashboard over a Cloudflare tunnel.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed", help="Build the deterministic SQLite database")

    p = sub.add_parser("serve", help="Serve over a Cloudflare tunnel (cloudflared required)")
    p.add_argument("--named", metavar="HOST", default=None,
                   help="Use a stable named tunnel mapped to this hostname")
    p.add_argument("--tunnel-name", default="mcp-demo",
                   help="cloudflared named-tunnel name (with --named)")
    p.add_argument("--host", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--path", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "seed":
        from .seed import main as seed_main
        seed_main()
        return 0
    if args.cmd == "serve":
        serve(named=args.named, tunnel_name=args.tunnel_name,
              host=args.host, port=args.port, path=args.path)
        return 0
    return 1  # pragma: no cover - argparse enforces a subcommand


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_cli.py -v`
Expected: PASS (all CLI tests green).

- [ ] **Step 5: Verify the console script is wired**

Run: `uv run mcp-apps --help && uv run mcp-apps serve --help`
Expected: argparse help for both; `serve` shows `--named/--tunnel-name/--host/--port/--path`.

- [ ] **Step 6: Commit**

```bash
git add src/sales_dashboard/cli.py tests/unit/test_cli.py
git commit -m "feat(cli): serve always tunnels + clean teardown; mcp-apps seed/serve" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 15: Remove superseded scripts & smoke test

**Files:**
- Delete: `scripts/run_server.sh`, `scripts/tunnel_quick.sh`, `scripts/tunnel_named.sh`
- Delete: `tests/smoke_client.py`

- [ ] **Step 1: Delete the files**

```bash
git rm scripts/run_server.sh scripts/tunnel_quick.sh scripts/tunnel_named.sh tests/smoke_client.py
rmdir scripts 2>/dev/null || true
```

- [ ] **Step 2: Verify nothing references them**

Run: `grep -rn "run_server.sh\|tunnel_quick\|tunnel_named\|smoke_client" --include="*.py" --include="*.md" . || echo "no references (README/DEMO rewritten in later tasks)"`
Expected: only matches inside `README.md` / `DEMO.md` (rewritten in Tasks 16/18) or none. No matches in `.py` files.

- [ ] **Step 3: Run the full suite**

Run: `uv run pytest -q`
Expected: all tests pass. (Coverage is enforced only in the final gate, Task 19.)

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "chore: remove shell scripts + smoke_client (replaced by CLI + in-memory tests)" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 16: README rewrite

**Files:**
- Modify: `README.md` (full replacement)

- [ ] **Step 1: Replace `README.md` with the OSS quickstart**

```markdown
# Interactive Sales Dashboard — an MCP App for Claude

[![License: MIT](https://img.shields.io/badge/License-MIT-informational.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)

A polished, **clickable** sales-analytics dashboard that renders **inline inside
Claude** (Cowork and regular chat) via the MCP Apps extension (SEP-1865, the
`ui://` resource pattern), served by a small Python server. Pick a date range,
click a region, or pick a product and the charts and table re-query live data and
re-render — a real app, not a screenshot.

![dashboard](docs/dashboard.png)

- **Server:** [FastMCP](https://gofastmcp.com) (native MCP Apps), streamable-HTTP.
- **Data:** stdlib `sqlite3`, seeded deterministically (~4,500 orders / 24 months).
- **UI:** one self-contained HTML doc — inline CSS/JS, **inline-SVG charts** (no CDN).
- **Reach:** a built-in Cloudflare tunnel exposes your laptop over HTTPS so Claude can reach it.

---

## Quickstart (≈60 seconds)

You need [**uv**](https://docs.astral.sh/uv/) and
[**cloudflared**](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
(`brew install cloudflared` on macOS). Then:

```bash
uv sync                      # create the venv + install (pinned)
uv run mcp-apps seed         # build db/sales.db (deterministic; safe to re-run)
uv run mcp-apps serve        # start server + open a public HTTPS tunnel
```

`serve` prints a banner — copy the URL:

```
==================================================================
  CONNECTOR URL — paste into Claude → Add custom connector:
      https://<random-words>.trycloudflare.com/mcp
==================================================================
```

Then in Claude: **Settings → Connectors → Add custom connector**, paste that URL
(including the trailing `/mcp`), enable it, and ask:

> **“Open the sales dashboard.”**

Leave `serve` running; press **Ctrl-C** to stop the server and tunnel together.

> `serve` always opens a tunnel. If `cloudflared` isn’t installed it stops
> immediately with an install hint — Claude runs in the cloud and can’t reach
> `localhost`, so a public HTTPS URL is required.

> The `*.trycloudflare.com` URL is **new every run**. For a stable URL on a domain
> you own, see [Stable URL](#stable-url-named-tunnel).

---

## Add it to Claude

1. **Settings → Connectors → Add custom connector.**
2. Name it (e.g. *Sales Dashboard*) and paste the HTTPS URL from `serve`,
   **including `/mcp`**. Save.
3. Enable it for the surface you’ll use (Cowork and/or chat), then ask Claude to
   open the dashboard.

> [!IMPORTANT]
> **Reconnect after every server restart.** The server keeps an in-memory
> session; restarting `serve` drops it and Claude shows *“Session not found.”*
> Toggle the connector off/on (or remove/re-add it) after each restart. This also
> makes Claude pick up UI changes.

---

## Use it

- “Open the sales dashboard.” · “Open the sales dashboard for APAC.” (pre-filtered)
- Click a **region bar** → the whole dashboard filters to it.
- **3M / 6M / 12M / All** presets or the date pickers → time range updates.
- Click a **top product** → the orders table filters to it.
- **Search** / click column headers to filter and sort; click a chip **×** to clear.

Each click is a live MCP tool call. Open the host devtools console to watch
`[mcp-app] ⇒ host` traffic with a matching `POST /mcp` in the server terminal.

---

## How it works

```
Claude (host)  ──MCP over HTTPS──▶  Cloudflare tunnel  ──▶  FastMCP server  ──▶  SQLite
     │  renders ui:// resource                                    │
     └── sandboxed iframe ◀── postMessage (JSON-RPC) ─────────────┘
```

- **Data tools** (`get_sales_summary`, `sales_by_month`, `sales_by_region`,
  `top_products`, `sales_by_rep`, `list_orders`) run SQL and return typed JSON.
  `get_dashboard_data` bundles everything so a filter change is one round-trip.
- **The app** is one tool, `open_sales_dashboard`, linked to the UI resource
  `ui://sales/dashboard-<hash>` via `_meta.ui.resourceUri`. The server inlines
  HTML/CSS/JS into one document and embeds default data so it paints instantly.
- **Interactivity** flows over the SEP-1865 `postMessage` bridge: the iframe does
  the `ui/initialize` handshake, reports its size, and calls the data tools on
  each filter change.

Built against **MCP Apps spec `2026-01-26`**, verified on FastMCP 3.4.2.

---

## Customize / re-skin

Everything tweakable lives in the **CONFIG block** at the top of
[`src/sales_dashboard/config.py`](src/sales_dashboard/config.py): theme colours,
date range & volume, regions, product catalogue & price bands, currency, server
host/port. After changing data settings, re-run `uv run mcp-apps seed`, then
restart `serve` and reconnect the connector.

---

## Develop & test

```bash
uv run pytest                       # full suite (unit + in-memory integration)
uv run ruff check .                 # lint
uv run mypy src                     # type-check
# coverage gate (the suite keeps ≥90%):
uv run pytest --cov=src/sales_dashboard --cov-report=term-missing --cov-fail-under=90
```

Tests need **no running server** — integration tests drive the server in-memory
via `fastmcp.Client`. For a bare local server (e.g. to poke at it with the MCP
Inspector), run `uv run server.py` and point
`npx @modelcontextprotocol/inspector` at `http://localhost:8000/mcp` (Streamable
HTTP). Editing `src/sales_dashboard/ui/*` changes the content hash in the `ui://`
URI automatically — restart `serve` and reconnect so Claude fetches the new URI.

### Stable URL (named tunnel)

One-time (opens a browser to log in):

```bash
cloudflared tunnel login
cloudflared tunnel create mcp-demo
cloudflared tunnel route dns mcp-demo mcp-demo.example.com
```

Then: `uv run mcp-apps serve --named mcp-demo.example.com` → stable connector URL
`https://mcp-demo.example.com/mcp`.

---

## Troubleshooting

| Symptom | Cause & fix |
|---------|-------------|
| **`serve` exits: “cloudflared was not found”** | Install cloudflared (see Quickstart). The tunnel is required. |
| **“Session not found” (-32600)** | Server was restarted; Claude holds a stale session. **Reconnect the connector.** |
| **App card “Unable to reach …”, no iframe** | UI-resource validation. `_meta.ui` is an object and the mimeType is `text/html;profile=mcp-app` (correct here). Re-add the connector; check `curl https://…/mcp` returns MCP JSON. |
| **Iframe mounts but spins forever** | The view must send `ui/notifications/size-changed`; this build does. |
| **Renders but not interactive** | An always-on overlay can eat clicks. This build hides overlays via `[hidden]{display:none!important}`. |
| **UI edits don’t show up** | Claude cached the old resource. The URI auto-busts on change — **restart + reconnect**. |

> **Note on exposure:** `serve` publishes your local server on a public HTTPS URL
> with **no authentication** — anyone with the URL can call the tools. The data is
> synthetic and the quick-tunnel URL is ephemeral, but don’t point this at real
> data without adding auth.

---

## Project layout

```
server.py                    bare local server (dev / MCP Inspector)
seed.py                      builds the SQLite DB
src/sales_dashboard/
  config.py                  ⭐ CONFIG block — theme / date range / volume / regions
  db.py                      sqlite helpers (injectable path)
  queries.py                 one SQL function per tool
  seed.py                    deterministic data generator
  server.py                  FastMCP: tools + ui:// resource; assembles the HTML
  cli.py                     `mcp-apps` CLI: seed + serve (tunnel)
  ui/                        dashboard.html / .css / bridge.js / charts.js / app.js
tests/
  unit/                      config, db, seed, queries, validation, ui-assembly, cli
  integration/               tools + app resource (in-memory FastMCP client)
docs/                        design specs, plans, screenshot
```

---

## Pinned versions

| Package | Version | | Package | Version |
|---------|---------|-|---------|---------|
| Python | 3.11+ | | pydantic | 2.13.4 |
| fastmcp | 3.4.2 | | starlette | 1.3.1 |
| mcp | 1.27.2 | | uvicorn | 0.49.0 |

MCP Apps is young and moving fast; this targets spec `2026-01-26`. The `bridge.js`
postMessage layer is isolated in one file so it can be adapted if a host’s
behaviour changes.

---

*Built by [dac.digital](https://dac.digital) · MIT licensed.*
```

- [ ] **Step 2: Verify links/paths resolve**

Run: `grep -n "mcp-apps seed\|mcp-apps serve\|server.py" README.md && test -f docs/dashboard.png && echo "screenshot present"`
Expected: commands referenced; screenshot present.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: rewrite README as an OSS quickstart (mandatory-tunnel CLI)" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 17: LICENSE

**Files:**
- Create: `LICENSE`

- [ ] **Step 1: Write `LICENSE` (MIT)**

```
MIT License

Copyright (c) 2026 dac.digital

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 2: Verify build still resolves the license**

Run: `uv sync && echo ok`
Expected: `ok` (the `license = { text = "MIT" }` + LICENSE file are consistent).

- [ ] **Step 3: Commit**

```bash
git add LICENSE
git commit -m "docs: add MIT LICENSE (© dac.digital)" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 18: DEMO.md rewrite + dashboard footer

**Files:**
- Modify: `DEMO.md` (full replacement)
- Modify: `src/sales_dashboard/ui/dashboard.html`
- Modify: `src/sales_dashboard/ui/dashboard.css`

- [ ] **Step 1: Replace `DEMO.md`**

```markdown
# Live demo — 4 steps

A tight script for presenting the dashboard inside Claude.

**Before the room:** `uv sync && uv run mcp-apps seed` once so the DB exists, and
install `cloudflared`.

---

### 1. Start the server + tunnel

```bash
uv run mcp-apps serve
```

Copy the printed **CONNECTOR URL** (`https://<random>.trycloudflare.com/mcp`).
*(For a stable URL on your own domain: `uv run mcp-apps serve --named mcp-demo.example.com`.)*

### 2. Add the connector in Claude

**Settings → Connectors → Add custom connector** → paste the `…/mcp` URL → save →
enable it for **Cowork**.

### 3. Open the dashboard

In a session, type **“Open the sales dashboard.”** It renders inline — KPI cards,
revenue-by-month line, revenue-by-region bars, top products, rep leaderboard, and
the orders table, populated from the seeded database on first paint.

### 4. Show it’s genuinely interactive

- **Click the “NA” bar** → the dashboard re-queries and filters to North America.
- **Pick “12M”** → the line chart and totals update for the trailing year.
- **Click a top product** → the orders table filters via a live `list_orders` call.

Each is a real MCP tool call over the SEP-1865 channel. Open the host devtools to
see `[mcp-app] ⇐ host` traffic.

> Closing line: *“The server is on my laptop; Claude reached it over an HTTPS
> tunnel, rendered my own `ui://` resource in a sandboxed iframe, and every click
> round-trips to my SQLite-backed tools.”*

---

**Fallback if rendering misbehaves:** run a bare local server (`uv run server.py`),
open the MCP Inspector (`npx @modelcontextprotocol/inspector`, Streamable HTTP →
`http://localhost:8000/mcp`), call `open_sales_dashboard`, and demo the tools
directly (see README → Troubleshooting).
```

- [ ] **Step 2: Add a subtle footer to the dashboard HTML**

In `src/sales_dashboard/ui/dashboard.html`, immediately before the closing
`</div>` of `<div id="app">` (i.e. right after the `error-banner` line), add:

```html
  <footer class="appfoot">Sales Dashboard · built by dac.digital</footer>
```

- [ ] **Step 3: Style the footer**

Append to `src/sales_dashboard/ui/dashboard.css`:

```css
/* ── Footer ──────────────────────────────────────────────── */
.appfoot { margin-top: 4px; text-align: center; font-size: 11px; color: var(--muted); }
```

- [ ] **Step 4: Verify the footer rides through assembly and tests still pass**

Run: `uv run pytest tests/unit/test_ui_assembly.py tests/integration/test_app_resource.py -q`
Expected: PASS (the assembled HTML still has no leftover markers; the content hash simply changed).

- [ ] **Step 5: Commit**

```bash
git add DEMO.md src/sales_dashboard/ui/dashboard.html src/sales_dashboard/ui/dashboard.css
git commit -m "docs: rewrite DEMO for the CLI; add subtle dac.digital footer" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Task 19: Final verification

**Files:** none (verification only)

- [ ] **Step 1: Full quality gate**

Run: `uv run ruff check . && uv run mypy src && uv run pytest --cov=src/sales_dashboard --cov-report=term-missing --cov-fail-under=90`
Expected: ruff clean; mypy clean; pytest all green with **coverage ≥ 90%** (the
explicit `--cov-fail-under=90` gate passes — this is the only place the gate
runs). If mypy flags stragglers, fix them inline
(add/adjust type hints — do not weaken the config); re-run.

- [ ] **Step 2: Determinism re-check**

Run: `uv run mcp-apps seed && uv run mcp-apps seed`
Expected: both runs print the same summary counts (deterministic rebuild).

- [ ] **Step 3: Fail-fast check (manual, optional — only if you can hide cloudflared)**

Run: `PATH=/usr/bin uv run mcp-apps serve --port 8123 ; echo "exit=$?"`
Expected: if `cloudflared` is not on that PATH, it prints the install hint and
`exit=2`, and **no server starts**. (Skip if cloudflared lives in `/usr/bin`.)

- [ ] **Step 4: Live smoke (manual, requires cloudflared + Claude)**

Run: `uv run mcp-apps serve`
Expected: a connector banner prints within a few seconds; adding it in Claude and
asking “open the sales dashboard” renders the app; **Ctrl-C** stops the server and
leaves no `cloudflared` process (`pgrep cloudflared` returns nothing).

- [ ] **Step 5: Final commit (if anything was fixed in Step 1)**

```bash
git add -A
git commit -m "chore: final lint/type/coverage pass" \
           -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Self-Review notes (for the implementer)

- **Coverage:** the only deliberately-uncovered code is marked `# pragma: no cover`
  — `_spawn_cloudflared`, `_run_server`, the `_terminate` kill-timeout branch, and
  `__main__`. Everything else is exercised. If coverage dips below 90%, look there
  first.
- **Type consistency:** validator signatures are `_valid_region(conn, region)` /
  `_resolve_range(conn, date_from, date_to)` everywhere (Task 8 + test_validation).
  CLI seams keep stable names: `parse_tunnel_url`, `build_connector_url`,
  `format_banner`, `wait_for_port`, `require_cloudflared`, `announce_tunnel`,
  `serve`, `main`.
- **Spec coverage:** tooling (T1) · injectable DB (T2–T4) · fixtures (T5) · seed
  (T6) · queries (T7) · server refactor + validation (T8) · UI assembly (T9) ·
  integration tools/resource (T10–T11) · CLI mandatory-tunnel + fail-fast
  (T12–T14) · cleanup (T15) · README/LICENSE/DEMO/footer (T16–T18) · final gate
  (T19). No spec requirement is unmapped.
```
