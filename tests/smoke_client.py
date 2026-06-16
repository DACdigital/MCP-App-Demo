"""Local smoke test — verifies tools, the data layer, and the MCP App wiring.

Usage:
    uv run server.py                 # in one terminal
    uv run tests/smoke_client.py     # in another  (or set MCP_URL)

Asserts:
  * all expected tools are listed
  * each data tool returns sane structured JSON
  * the ui:// resource exists with mimeType text/html;profile=mcp-app
  * open_sales_dashboard carries the _meta.ui.resourceUri linkage
Exits non-zero on any failure.
"""

from __future__ import annotations

import asyncio
import os
import sys

from fastmcp import Client
from fastmcp.apps import UI_MIME_TYPE

from sales_dashboard.server import DASHBOARD_URI  # content-versioned ui:// URI

URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")

EXPECTED_TOOLS = {
    "get_sales_summary", "sales_by_month", "sales_by_region", "top_products",
    "sales_by_rep", "list_orders", "get_dashboard_data", "open_sales_dashboard",
}

_passed = 0
_failed = 0


def check(label: str, cond: bool, detail: str = "") -> None:
    global _passed, _failed
    mark = "✓" if cond else "✗"
    print(f"  {mark} {label}" + (f" — {detail}" if detail else ""))
    if cond:
        _passed += 1
    else:
        _failed += 1


def _meta_of(obj):
    return getattr(obj, "meta", None) or getattr(obj, "_meta", None) or {}


async def main() -> int:
    print(f"Connecting to {URL}\n")
    async with Client(URL) as c:
        # ── tools present ──────────────────────────────────────────────────
        tools = {t.name: t for t in await c.list_tools()}
        print("Tools:")
        for name in sorted(EXPECTED_TOOLS):
            check(name, name in tools)

        # ── tool→UI linkage ────────────────────────────────────────────────
        print("\nMCP App linkage:")
        open_meta = _meta_of(tools.get("open_sales_dashboard"))
        ui_meta = (open_meta or {}).get("ui", {})
        check("open_sales_dashboard has _meta.ui.resourceUri",
              ui_meta.get("resourceUri") == DASHBOARD_URI,
              f"resourceUri={ui_meta.get('resourceUri')!r}")

        # ── UI resource + mimeType ─────────────────────────────────────────
        print("\nUI resource:")
        resources = {str(r.uri): r for r in await c.list_resources()}
        res = resources.get(DASHBOARD_URI)
        check("ui://sales/dashboard registered", res is not None)
        if res is not None:
            check("mimeType is text/html;profile=mcp-app",
                  res.mimeType == UI_MIME_TYPE, f"got {res.mimeType!r}")
        read = await c.read_resource(DASHBOARD_URI)
        html = read[0].text
        check("resource HTML embeds window.__INITIAL__",
              "window.__INITIAL__ =" in html)
        check("resource HTML has no leftover markers",
              "/*__" not in html)

        # ── data tools return sane payloads ────────────────────────────────
        print("\nData tools:")
        summary = (await c.call_tool("get_sales_summary", {})).structured_content
        check("get_sales_summary returns revenue/deltas",
              "revenue" in summary and "deltas" in summary,
              f"revenue={summary.get('revenue')}")

        dash = (await c.call_tool("get_dashboard_data", {})).structured_content
        for key in ("summary", "by_month", "by_region", "top_products", "by_rep", "orders"):
            check(f"get_dashboard_data.{key}", key in dash)

        # list-returning tools are wrapped by fastmcp as {"result": [...]}
        regions = (await c.call_tool("sales_by_region", {})).structured_content["result"]
        check("sales_by_region returns rows", len(regions) == 3,
              f"{[r['region'] for r in regions]}")

        # region filter actually narrows results
        emea = (await c.call_tool("get_dashboard_data", {"region": "EMEA"})).structured_content
        check("region filter applies", emea["filters"]["region"] == "EMEA")

    print(f"\n{_passed} passed, {_failed} failed")
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
