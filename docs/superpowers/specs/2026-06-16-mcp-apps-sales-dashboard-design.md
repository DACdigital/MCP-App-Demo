# MCP Apps Sales Dashboard — Design

Date: 2026-06-16
Status: Approved (design); pending spec review

## Goal

A complete, runnable demo: an **interactive, clickable** sales dashboard rendered
**inline inside Claude Cowork** via the MCP Apps extension (SEP-1865, `ui://`
resource pattern), served by a local Python MCP server, reached over public
HTTPS through a Cloudflare tunnel and added to Claude as a custom remote
connector.

Interactive = clicking a region bar, picking a date range, or clicking a product
re-queries live data tools and re-renders the affected widgets. Not a static
screenshot.

## Verified protocol facts (live docs, 2026-06-16 — these override training data)

Authoritative spec: `modelcontextprotocol/ext-apps`, spec version `2026-01-26`.

- **UI resource mimeType:** `text/html;profile=mcp-app`.
  (The Nov-2025 blog's `text/html+mcp` is superseded.)
- **Tool→UI linkage:** `_meta.ui = { resourceUri, visibility }` (nested object).
  `visibility` ∈ `["model","app"]`. `"model"` = agent can call; `"app"` = the
  app/iframe can call from the same connection. (The flat `ui/resourceUri` form
  is the older shape.)
- **`ui://` scheme:** `ui://{server}/{path}`, registered as a standard MCP
  resource with the mimeType above; host fetches via `resources/read`.
- **iframe ↔ host channel:** JSON-RPC 2.0 over `window.postMessage`. View→Host:
  `ui/initialize` handshake, then `tools/call`, `resources/read`, etc. Host→View
  notifications: `ui/notifications/tool-input` (initial args),
  `ui/notifications/tool-result` (CallToolResult), `ui/notifications/size-changed`,
  `ui/notifications/host-context-changed`, `ui/resource-teardown`.
- **Sandbox CSP (default, restrictive):**
  `default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' data:; connect-src 'none';`
  → **inline scripts/styles allowed; external CDNs + network blocked** unless
  allowlisted via `_meta.ui.csp` (`resourceDomains`, `connectDomains`, …).
- **Frame sizing:** no `PREFERRED_FRAME_SIZE` key. Use `containerDimensions` in
  `HostContext` + `ui/notifications/size-changed`.

## Stack & pinned versions

- **`fastmcp[apps]` ≥ 3.4.2** (standalone, jlowin/PrefectHQ) — native SEP-1865
  Apps: `@mcp.tool(app=AppConfig(resource_uri="ui://..."))` + `@mcp.resource("ui://...")`,
  auto-sets `text/html;profile=mcp-app`, handles CSP/sandbox/result delivery.
  Transport: `mcp.run(transport="http", host="0.0.0.0", port=8000)` → `/mcp`.
- **stdlib `sqlite3`**; Python ≥ 3.13.
- **`cloudflared`** (external binary) for the tunnel.
- No `prefab-ui` (we use the custom-HTML path), no charting lib, no DB server.
- README records exact versions from `uv pip list` after install.

Rejected alternatives:
- Official `mcp` SDK (1.27.x): no high-level Apps API → all `ui://`/`_meta`
  hand-rolled. Documented as fallback only.
- `mcp-ui-server` (1.0.0): works, but uses an **older** postMessage shape
  (`type:'tool'`/`messageId`/`ui-message-response`) that may not match Cowork's
  SEP-1865 host. Documented as fallback only.

## Project layout

```
seed.py            # thin entry → src pkg (uv run seed.py)
server.py          # thin entry → builds/runs FastMCP (uv run server.py)
src/sales_dashboard/
  __init__.py
  config.py        # CONFIG block: theme colors, date range, volume, regions, categories, db path
  db.py            # sqlite connect + helpers
  queries.py       # one SQL fn per tool
  server.py        # FastMCP: tools + ui:// resource; assembles self-contained HTML
  ui/
    dashboard.html # template
    dashboard.css  # light-neutral + indigo theme (colors injected from config)
    bridge.js      # SEP-1865 postMessage bridge (isolated, swappable)
    charts.js      # inline SVG line + bar renderers
    app.js         # filter wiring → tools/call → re-render
scripts/
  run_server.sh    # 0.0.0.0:8000/mcp (host/port via env)
  tunnel_quick.sh  # cloudflared quick tunnel; prints exact .../mcp URL
  tunnel_named.sh  # named tunnel → mcp-demo.example.com
tests/
  smoke_client.py  # fastmcp Client: list tools, call each, read ui:// resource, assert mimeType + _meta
db/                # gitignored; holds sales.db
README.md
DEMO.md
.gitignore
```

`seed.py` and `server.py` at repo root are thin entrypoints (satisfy
`uv run seed.py` / `uv run server.py` acceptance criteria) that import the
package. UI assets live as separate files for editing; `src/.../server.py`
**inlines css + js + initial-data JSON into one self-contained HTML string** at
resource-build time, because the sandboxed iframe cannot fetch local assets.

## Database (deterministic seed)

Seeded `random.Random(SEED)` for reproducibility. Schema:

- `products(id, name, category, unit_price)`
- `regions(id, name)` — EMEA, NA, APAC
- `sales_reps(id, name, region_id)`
- `customers(id, name, region_id)`
- `orders(id, order_date, customer_id, rep_id, region_id)`
- `order_lines(id, order_id, product_id, qty, unit_price, line_total)`

~18–24 months of orders with monthly seasonality + weekly pattern + growth trend
+ per-region/product weights; ~15–25 products across 3–4 categories; 8–12 reps;
a few thousand order lines. Revenue = Σ `line_total`. All volume/date/theme knobs
in the `config.py` CONFIG block for one-place reskinning.

## MCP tools

Data tools (typed, validated inputs, structured JSON out, `visibility:["model","app"]`):

- `get_sales_summary(date_from, date_to, region?)` → revenue, order count, AOV,
  units, + period-over-period deltas (current vs previous equal-length period).
- `sales_by_month(date_from, date_to, region?)` → time series (line chart).
- `sales_by_region(date_from, date_to)` → revenue per region (bar chart).
- `top_products(date_from, date_to, region?, limit)` → ranked products.
- `sales_by_rep(date_from, date_to, region?)` → rep leaderboard.
- `list_orders(date_from, date_to, region?, product?, limit, sort)` → table rows.

Convenience aggregate (what the iframe calls):

- `get_dashboard_data(date_from, date_to, region?)` → bundles summary + month
  series + region breakdown + top_products + reps + orders in **one** call, so a
  filter change is one round-trip, not six. `visibility:["model","app"]`.

App tool:

- `open_sales_dashboard(date_from?, date_to?, region?)` →
  `_meta.ui.resourceUri = ui://sales/dashboard`, `visibility:["model"]`. Returns
  the UI resource so the host renders the dashboard inline.

## UI resource & interactivity

- **`ui://sales/dashboard`** registered via `@mcp.resource`. Its HTML embeds
  default-range data as `window.__INITIAL__` so the dashboard **paints instantly
  on open with zero round-trip**.
- **`bridge.js`** — hand-rolled vanilla-JS SEP-1865 bridge: performs the
  `ui/initialize` handshake, sends `tools/call`, and resolves on the matching
  `ui/notifications/tool-result`. Inline JS is CSP-allowed; no external deps.
  **Isolated in one file so it can be swapped** if Cowork's host turns out to
  speak a different message shape.
- **`app.js`** — filter wiring. Clicking a region bar, choosing a date range, or
  clicking a product fires one `get_dashboard_data` call and re-renders the
  affected widgets. Includes loading, empty, and error states.
- **`charts.js`** — inline-SVG revenue line chart + region bar chart, hand
  rendered, no CDN dependency (guaranteed render in the sandbox).
- Sizing handled via `ui/notifications/size-changed`.

### Dashboard UI contents

Header (title + global date-range control + region filter) · KPI cards (revenue,
orders, AOV, units, each with period-over-period delta) · revenue-by-month line
chart · revenue-by-region bar chart · top-products panel · rep leaderboard ·
sortable + searchable orders table. **Theme: light neutral + indigo accent**,
flat cards, clean sans typography, currency/number formatting; theme colors
sourced from `config.py`.

## Reachability (laptop → Cowork)

Cowork's sandboxed VM cannot reach localhost → server exposed over public HTTPS.

- `scripts/run_server.sh` → binds `0.0.0.0:8000`, endpoint `/mcp` (host/port via
  env vars).
- **Option A (quick, ephemeral):** `tunnel_quick.sh` runs
  `cloudflared tunnel --url http://localhost:8000`, parses the printed
  `https://<random>.trycloudflare.com` URL, and prints the exact connector URL
  (`…/mcp`) to paste.
- **Option B (stable):** `tunnel_named.sh` + README steps for a named tunnel
  mapped to `mcp-demo.example.com` (cloudflared config + DNS CNAME).
- README: Claude → Settings → Connectors → Add custom connector → paste the
  HTTPS `…/mcp` URL → enable in Cowork → ask Claude to open the sales dashboard.

## Local testing

- `tests/smoke_client.py` (fastmcp `Client` against `http://localhost:8000/mcp`):
  lists tools, calls each data tool, reads the `ui://` resource, and asserts the
  resource mimeType is `text/html;profile=mcp-app` and that
  `open_sales_dashboard` carries `_meta.ui.resourceUri`.
- README documents using the MCP Inspector against the local `/mcp` endpoint and
  how to confirm the mimeType + `_meta` linkage before involving the tunnel.

## Milestones (validate-render-first)

Cowork's MCP-Apps rendering is unproven in this setup, so we prove the render +
postMessage path on a trivial app before investing in dashboard polish.

1. uv project setup + pinned deps.
2. `seed.py` — deterministic SQLite.
3. Data tools + `get_dashboard_data`, verified by `tests/smoke_client.py`.
4. **🚦 GATE — hello-world MCP App:** minimal `ui://` resource + open tool.
   Verify it renders, and confirm the **actual** postMessage shape via MCP
   Inspector locally, then inline in Cowork over a quick tunnel. Adjust
   `bridge.js` to the observed shape if it deviates from the spec.
5. Full dashboard HTML/CSS/SVG + bridge wired to `get_dashboard_data`.
6. Reachability scripts + README + DEMO.md.

## Acceptance criteria

- `uv sync && uv run seed.py && uv run server.py` works on a clean machine.
- `cloudflared tunnel --url http://localhost:8000` yields an HTTPS URL that, added
  as a custom connector, exposes the tools in Claude/Cowork.
- Asking Claude in Cowork to open the dashboard renders it inline.
- KPIs/charts/table reflect the seeded DB; changing region or date filter
  live-updates via real tool calls (verifiable, not faked).
- Code typed, commented at non-obvious parts, free of secrets.

## Confirmed decisions

1. Build the iframe bridge to SEP-1865; M4 is a hard gate to confirm Cowork's
   real message shape; bridge isolated for swap.
2. Add `get_dashboard_data` beyond the six specified tools (one round-trip per
   filter change).
3. Plain shell scripts (no `justfile`) to stay zero-dep.

## Open questions

None.
