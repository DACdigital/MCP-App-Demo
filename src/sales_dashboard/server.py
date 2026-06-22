"""FastMCP server exposing sales data tools + the dashboard MCP App.

Run with `uv run server.py` (root entrypoint forwards here).

Wiring verified against fastmcp 3.4.2 / SEP-1865:
  * UI resource  →  @mcp.resource(uri, app=True)  ⇒ mimeType text/html;profile=mcp-app
  * Tool linkage →  @mcp.tool(app=AppConfig(resource_uri=..., visibility=[...]))
                    ⇒ _meta.ui = {resourceUri, visibility}
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from fastmcp.apps import AppConfig, ResourceCSP
from pydantic import Field

from . import config as C
from . import queries as Q
from .db import connect

mcp = FastMCP("Sales Dashboard")

# Content-hash the UI assets into the resource URI so every change to the HTML/
# CSS/JS yields a NEW ui:// URI. Hosts (claude.ai) prefetch and cache UI
# resources by URI; a stable URI means code changes never reach the iframe. A
# content-versioned URI busts that cache on change and stays stable otherwise.
def _ui_version() -> str:
    h = hashlib.sha256()
    for name in ("dashboard.html", "dashboard.css", "bridge.js", "charts.js", "app.js"):
        h.update((C.UI_DIR / name).read_bytes())
    return h.hexdigest()[:8]


DASHBOARD_URI = f"{C.DASHBOARD_URI}-{_ui_version()}"

# ── validation helpers ───────────────────────────────────────────────────────


def _valid_date(value: str, field: str) -> str:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"{field} must be ISO 'YYYY-MM-DD', got {value!r}") from exc
    return value


def _valid_region(conn: sqlite3.Connection, region: str | None) -> str | None:
    if region in (None, "", "All", "all"):
        return None
    allowed = Q.region_names(conn)
    if region not in allowed:
        raise ValueError(f"region must be one of {allowed} or omitted, got {region!r}")
    return region


def _resolve_range(
    conn: sqlite3.Connection,
    date_from: str | None,
    date_to: str | None,
) -> tuple[str, str]:
    """Fall back to the full seeded range when a bound is omitted."""
    bounds = Q.data_bounds(conn)
    df = _valid_date(date_from, "date_from") if date_from else bounds["min"]
    dt = _valid_date(date_to, "date_to") if date_to else bounds["max"]
    if df > dt:
        raise ValueError(f"date_from ({df}) must be <= date_to ({dt})")
    return df, dt


# ── data tools (visible to both model and app) ───────────────────────────────

_BOTH: list[Literal["app", "model"]] = ["model", "app"]
_MODEL_ONLY: list[Literal["app", "model"]] = ["model"]

DateFrom = Annotated[
    str | None,
    Field(default=None, description="ISO start date YYYY-MM-DD; omit for earliest"),
]
DateTo = Annotated[
    str | None,
    Field(default=None, description="ISO end date YYYY-MM-DD; omit for latest"),
]
Region = Annotated[
    str | None,
    Field(default=None, description="EMEA | NA | APAC; omit for all regions"),
]


@mcp.tool(app=AppConfig(visibility=_BOTH))
def get_sales_summary(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
) -> dict[str, Any]:
    """Headline KPIs (revenue, orders, AOV, units) with period-over-period deltas."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.get_sales_summary(conn, df, dt, region)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def sales_by_month(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
) -> list[dict[str, Any]]:
    """Monthly revenue time series for the line chart."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.sales_by_month(conn, df, dt, region)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def sales_by_region(
    date_from: DateFrom = None,
    date_to: DateTo = None,
) -> list[dict[str, Any]]:
    """Revenue per region for the bar chart."""
    with connect() as conn:
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.sales_by_region(conn, df, dt)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def top_products(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
    limit: Annotated[int, Field(default=8, ge=1, le=50)] = 8,
) -> list[dict[str, Any]]:
    """Top products ranked by revenue."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.top_products(conn, df, dt, region, limit)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def sales_by_rep(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
) -> list[dict[str, Any]]:
    """Sales-rep leaderboard by revenue."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.sales_by_rep(conn, df, dt, region)


@mcp.tool(app=AppConfig(visibility=_BOTH))
def list_orders(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
    product: Annotated[
        str | None, Field(default=None, description="exact product name filter")
    ] = None,
    limit: Annotated[int, Field(default=50, ge=1, le=500)] = 50,
    sort: Literal["date_desc", "date_asc", "total_desc", "total_asc"] = "date_desc",
) -> list[dict[str, Any]]:
    """Order rows for the orders table."""
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return Q.list_orders(conn, df, dt, region, product, limit, sort)


def _dashboard_payload(
    conn: sqlite3.Connection,
    df: str,
    dt: str,
    region: str | None,
) -> dict[str, Any]:
    """Everything the dashboard needs in one shot (one round-trip per filter)."""
    return {
        "filters": {"date_from": df, "date_to": dt, "region": region},
        "summary": Q.get_sales_summary(conn, df, dt, region),
        "by_month": Q.sales_by_month(conn, df, dt, region),
        "by_region": Q.sales_by_region(conn, df, dt),
        "top_products": Q.top_products(conn, df, dt, region, 8),
        "by_rep": Q.sales_by_rep(conn, df, dt, region),
        "orders": Q.list_orders(conn, df, dt, region, None, 100, "date_desc"),
    }


@mcp.tool(app=AppConfig(visibility=_BOTH))
def get_dashboard_data(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
) -> dict[str, Any]:
    """Bundle of every dashboard widget's data for one filter selection.

    This is what the dashboard calls when a filter changes — one round-trip
    refreshes KPIs, both charts, the product/rep panels, and the orders table.
    """
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        return _dashboard_payload(conn, df, dt, region)


# ── the MCP App: dashboard UI resource + the tool that opens it ───────────────


def _read_ui(name: str) -> str:
    return (C.UI_DIR / name).read_text(encoding="utf-8")


def build_dashboard_html() -> str:
    """Assemble one self-contained HTML doc: inline CSS+JS + embedded initial data.

    The sandboxed iframe can't fetch local assets, so everything is inlined.
    Default-range data is embedded as window.__INITIAL__ for instant first paint.
    """
    with connect() as conn:
        bounds = Q.data_bounds(conn)
        regions = Q.region_names(conn)
        initial = _dashboard_payload(conn, bounds["min"], bounds["max"], None)

    app_config = {
        "currency": C.CURRENCY_SYMBOL,
        "currencyCode": C.CURRENCY_CODE,
        "theme": C.THEME,
        "regions": regions,
        "bounds": bounds,
        "defaultFrom": bounds["min"],
        "defaultTo": bounds["max"],
        "dashboardUri": DASHBOARD_URI,
    }

    theme_vars = "\n".join(
        f"  --{k.replace('_', '-')}: {v};" for k, v in C.THEME.items()
    )

    html = _read_ui("dashboard.html")
    replacements = {
        "/*__THEME_VARS__*/": theme_vars,
        "/*__CSS__*/": _read_ui("dashboard.css"),
        "/*__BRIDGE_JS__*/": _read_ui("bridge.js"),
        "/*__CHARTS_JS__*/": _read_ui("charts.js"),
        "/*__APP_JS__*/": _read_ui("app.js"),
        "/*__CONFIG_JSON__*/": json.dumps(app_config),
        "/*__INITIAL_JSON__*/": json.dumps(initial),
    }
    for marker, value in replacements.items():
        html = html.replace(marker, value)
    return html


# NOTE: use app=AppConfig() (not app=True) so the resource's _meta.ui is an
# OBJECT ({}), not the boolean `true`. claude.ai validates a UI resource's
# _meta.ui as an object and rejects `true` with a Zod "expected object" error,
# which silently prevents the app iframe from mounting.
@mcp.resource(
    DASHBOARD_URI,
    # Allowlist Google Fonts so the sandboxed iframe can load Poppins (see the
    # <link> in ui/dashboard.html). ResourceCSP only declares allowed *domains*
    # (resource_domains => script/style/img/font origins) — there is no `data:`
    # knob, so the font must come from a domain, not an inline base64 @font-face.
    app=AppConfig(
        csp=ResourceCSP(
            resource_domains=["https://fonts.googleapis.com", "https://fonts.gstatic.com"],
        ),
    ),
    name="Sales Dashboard",
    description="Interactive sales analytics dashboard",
)
def dashboard_resource() -> str:
    """Serve the assembled dashboard HTML as the ui:// app resource."""
    return build_dashboard_html()


@mcp.tool(app=AppConfig(resource_uri=DASHBOARD_URI, visibility=_MODEL_ONLY))
def open_sales_dashboard(
    date_from: DateFrom = None,
    date_to: DateTo = None,
    region: Region = None,
) -> dict[str, Any]:
    """Open the interactive sales dashboard inline.

    Renders KPI cards, revenue-by-month and revenue-by-region charts, a
    top-products panel, a rep leaderboard, and a searchable orders table.
    The user can then change the date range or region right inside the app.
    """
    with connect() as conn:
        region = _valid_region(conn, region)
        df, dt = _resolve_range(conn, date_from, date_to)
        payload = _dashboard_payload(conn, df, dt, region)
    return {
        "status": "Dashboard opened.",
        "applied_filters": payload["filters"],
        "data": payload,
    }


def run(
    host: str | None = None,
    port: int | None = None,
    path: str | None = None,
    stateless: bool | None = None,
) -> None:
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
    mcp.run(
        transport="http",
        host=host,
        port=port,
        path=path,
        stateless_http=stateless,
    )


if __name__ == "__main__":
    run()
