"""Central configuration for the sales-dashboard demo.

╔══════════════════════════════════════════════════════════════════════════╗
║  CONFIG BLOCK — everything you'd reasonably want to reskin lives here.      ║
║  Change the theme, date range, data volume, regions, or categories in one  ║
║  place, re-run `uv run seed.py`, and the whole dashboard re-themes.         ║
╚══════════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import os
from pathlib import Path

# ── Paths ───────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "db" / "sales.db"
UI_DIR = Path(__file__).resolve().parent / "ui"

# ── Server (override via MCP_HOST / MCP_PORT / MCP_PATH env vars) ───────────
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000
SERVER_PATH = "/mcp"

# ── UI resource identity ─────────────────────────────────────────────────────
DASHBOARD_URI = "ui://sales/dashboard"

# ── Seed determinism ─────────────────────────────────────────────────────────
SEED = 42

# ── Date range & volume ──────────────────────────────────────────────────────
# The seed generates daily orders from START_DATE for MONTHS months.
START_DATE = "2024-07-01"
MONTHS = 24
# Base orders per day; actual count is modulated by seasonality/weekday/growth.
BASE_ORDERS_PER_DAY = 6
ANNUAL_GROWTH = 0.18  # ~18% YoY upward trend
N_CUSTOMERS = 60
LINES_PER_ORDER = (1, 5)  # inclusive range of distinct products per order
UNITS_PER_LINE = (1, 12)  # inclusive range of units per line

# ── Currency / formatting ────────────────────────────────────────────────────
CURRENCY_SYMBOL = "$"
CURRENCY_CODE = "USD"

# ── Regions (name, share weight, seasonal-peak month 1-12) ───────────────────
# share weight biases how many orders land in each region.
# peak_month shifts each region's seasonality so the demo looks alive.
REGIONS = [
    {"name": "EMEA", "weight": 1.0, "peak_month": 11},
    {"name": "NA", "weight": 1.3, "peak_month": 12},
    {"name": "APAC", "weight": 0.8, "peak_month": 2},
]

# ── Sales reps per region ────────────────────────────────────────────────────
REPS_PER_REGION = 3  # → REPS_PER_REGION * len(REGIONS) total reps

# ── Product catalogue (category → list of product names) ─────────────────────
# Prices are auto-assigned per category price band (below).
PRODUCT_CATALOGUE = {
    "Platform": ["Core Platform", "Platform Pro", "Platform Enterprise", "Edge Node"],
    "Analytics": ["Insight Lite", "Insight Pro", "Forecast Engine", "Anomaly Guard"],
    "Security": ["Shield Basic", "Shield Plus", "Vault", "Sentinel", "Access Broker"],
    "Add-ons": ["Connector Pack", "Priority Support", "Onboarding", "Extra Seats"],
}
# Per-category (min, max) unit price band, in CURRENCY_CODE.
CATEGORY_PRICE_BANDS = {
    "Platform": (4000, 22000),
    "Analytics": (1500, 9000),
    "Security": (1200, 14000),
    "Add-ons": (200, 2500),
}

# ── Theme (dac.digital — light neutral + orange→magenta gradient) ────────────
# Injected into the dashboard CSS (as --custom-properties) and into
# window.__CONFIG__.theme (so charts.js can read the gradient stops).
THEME = {
    "bg": "#f5f5f5",
    "surface": "#ffffff",
    "surface_alt": "#fafafa",
    "border": "#e6e6e6",
    "text": "#2d2d2d",
    "muted": "#787878",
    "accent": "#ff2882",        # dac magenta — links, selected, focus, sort
    "accent_soft": "#ffeaf2",   # pink wash for hover / selected backgrounds
    "positive": "#16a34a",      # green — growth (KPI delta up)
    "negative": "#ff3f44",      # dac coral-red — KPI delta down / errors
    "grid": "#eeeeee",
    "grad_from": "#ff5308",     # hero gradient — orange (matches the dac logo)
    "grad_to": "#ff27b8",       # hero gradient — magenta
    "font": (
        "'Poppins', -apple-system, BlinkMacSystemFont, 'Segoe UI', "
        "Roboto, Helvetica, Arial, sans-serif"
    ),
}


def resolve_db_path() -> Path:
    """The DB path to use: ``$MCP_DB_PATH`` when set (tests/overrides), else the default."""
    env = os.environ.get("MCP_DB_PATH")
    return Path(env) if env else DB_PATH
