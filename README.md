# Interactive Sales Dashboard — an MCP App for Claude

A polished, **clickable** sales-analytics dashboard that renders **inline inside
Claude** (Cowork and regular chat) via the MCP Apps extension (SEP-1865, the
`ui://` resource pattern), served by a small local Python server. Pick a date
range, click a region, or pick a product and the charts and table re-query live
data and re-render — it's a real app, not a screenshot.

![dashboard](docs/dashboard.png)

- **Server:** [FastMCP](https://gofastmcp.com) (standalone, native MCP Apps), streamable-HTTP.
- **Data:** stdlib `sqlite3`, seeded deterministically (~4,500 orders over 24 months).
- **UI:** one self-contained HTML doc — inline CSS/JS, **inline-SVG charts** (no CDN).
- **Reach:** a Cloudflare tunnel exposes your laptop over HTTPS; add it to Claude as a custom connector.

---

## Table of contents

1. [Prerequisites](#1-prerequisites)
2. [Run it locally (3 commands)](#2-run-it-locally-3-commands)
3. [Expose it over HTTPS](#3-expose-it-over-https)
4. [Add it to Claude](#4-add-it-to-claude)
5. [Use it](#5-use-it)
6. [How it works](#6-how-it-works)
7. [Customize / re-skin](#7-customize--re-skin)
8. [Local testing & dev loop](#8-local-testing--dev-loop)
9. [Troubleshooting](#9-troubleshooting)
10. [Project layout](#10-project-layout)
11. [Pinned versions](#11-pinned-versions)

---

## 1. Prerequisites

| Tool | Why | Install |
|------|-----|---------|
| [**uv**](https://docs.astral.sh/uv/) | the only package/env manager used here | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| **Python ≥ 3.13** | runtime (uv can fetch it for you) | `uv python install 3.13` |
| [**cloudflared**](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) | public HTTPS tunnel to your laptop | macOS: `brew install cloudflared` |
| **Claude** with custom connectors | renders the app inline | a Claude plan that allows adding custom connectors |

No `pip` / `poetry` / `conda`, and no database server.

---

## 2. Run it locally (3 commands)

```bash
uv sync            # create the venv + install dependencies (pinned)
uv run seed.py     # build db/sales.db (deterministic; safe to re-run)
uv run server.py   # serve http://0.0.0.0:8000/mcp
```

Leave the server running. That's the whole local setup — the next step makes it
reachable from Claude.

> **Tip:** `./scripts/run_server.sh` does the same with sensible defaults and
> prints the local URL. Host/port/path are overridable via `MCP_HOST`,
> `MCP_PORT`, `MCP_PATH`.

---

## 3. Expose it over HTTPS

Claude runs in the cloud and **cannot reach `localhost`**, so the server must be
public over HTTPS. With the server still running, open a tunnel in a second
terminal.

### Option A — quick tunnel (zero config, ephemeral) — recommended for a first run

```bash
./scripts/tunnel_quick.sh
```

It runs `cloudflared tunnel --url http://localhost:8000` and prints the exact
connector URL to paste:

```
==================================================================
  CONNECTOR URL — paste this into Claude → Add custom connector:
      https://<random-words>.trycloudflare.com/mcp
==================================================================
```

> The `.trycloudflare.com` URL is **new every run**. Re-add/update the connector
> whenever it changes.

### Option B — stable tunnel on your own domain

One-time setup (opens a browser to log in):

```bash
cloudflared tunnel login
cloudflared tunnel create mcp-demo
cloudflared tunnel route dns mcp-demo mcp-demo.yourdomain.com
```

Then any time:

```bash
TUNNEL_HOSTNAME=mcp-demo.yourdomain.com ./scripts/tunnel_named.sh
# → stable connector URL: https://mcp-demo.yourdomain.com/mcp
```

---

## 4. Add it to Claude

1. **Claude → Settings → Connectors → Add custom connector.**
2. Give it a name (e.g. *Sales Dashboard*) and paste the HTTPS URL from step 3 —
   **including the trailing `/mcp`**. Save.
3. Make sure the connector is **enabled** for the surface you'll use (Cowork
   and/or chat).
4. Start a conversation and ask:

   > **“Open the sales dashboard.”**

   Claude calls the `open_sales_dashboard` tool and the dashboard renders inline.

> [!IMPORTANT]
> **Reconnect after every server restart.** The server keeps an in-memory
> session; when you restart `server.py`, the old session is gone and Claude will
> show *“Session not found.”* Toggle the connector off/on (or remove/re-add it)
> after each restart so Claude establishes a fresh session. This also makes
> Claude pick up any UI changes (see [§8](#8-local-testing--dev-loop)).

---

## 5. Use it

Type a prompt, then interact with the rendered app directly:

**Prompts**
- “Open the sales dashboard.”
- “Open the sales dashboard for APAC.” → opens pre-filtered.
- “Open the dashboard and tell me what stands out.” → Claude reads the data while you see it.

**Clicks (live — each re-queries your local data)**
- Click a **region bar** → the whole dashboard filters to that region.
- Use the **3M / 6M / 12M / All** presets or the date pickers → time range updates.
- Click a **top product** → the orders table filters to it.
- **Search** / click column headers in the orders table to filter and sort.
- Click the **×** on a filter chip to clear it.

You can confirm interactivity is real: open your browser devtools console and
watch `[mcp-app] ⇒ host: {tools/call …}` fire on each click, with a matching
`POST /mcp` in the server terminal.

---

## 6. How it works

```
Claude (host)  ──MCP over HTTPS──▶  Cloudflare tunnel  ──▶  server.py (FastMCP)  ──▶  SQLite
     │  renders ui:// resource                                      │
     └── sandboxed iframe ◀── postMessage (JSON-RPC) ──────────────┘
```

- **Data tools** (`get_sales_summary`, `sales_by_month`, `sales_by_region`,
  `top_products`, `sales_by_rep`, `list_orders`) run SQL against the seeded
  SQLite DB and return typed JSON. `get_dashboard_data` bundles everything for
  one filter selection so a click is a single round-trip.
- **The app** is one tool, `open_sales_dashboard`, linked to the UI resource
  `ui://sales/dashboard-<hash>` via `_meta.ui.resourceUri`. The server inlines
  the HTML/CSS/JS into one self-contained document and embeds default data so it
  paints instantly.
- **Interactivity** flows over the SEP-1865 `postMessage` bridge: the iframe
  performs the `ui/initialize` handshake, reports its size, and calls
  `get_dashboard_data` / `list_orders` on each filter change, re-rendering the
  affected widgets.

Built against **MCP Apps spec `2026-01-26`** and verified on FastMCP 3.4.2. The
non-obvious requirements this implementation satisfies (so you don't have to
re-discover them): the UI resource's `_meta.ui` must be an **object**; the
transport must be **stateful** (Claude opens a GET SSE stream); the view must
complete the handshake (`ui/initialize` with an **`appInfo`** field →
`ui/notifications/initialized`), **answer host requests** (`ping`,
`ui/resource-teardown`), and **report its size** (`ui/notifications/size-changed`);
and the `ui://` URI is **content-hashed** so Claude's resource cache busts when
the UI changes.

---

## 7. Customize / re-skin

Everything tweakable lives in the **CONFIG block** at the top of
[`src/sales_dashboard/config.py`](src/sales_dashboard/config.py):

- **Theme** — colors, accent, fonts (`THEME`).
- **Date range & volume** — `START_DATE`, `MONTHS`, order volume, seed.
- **Regions** — names, weights, seasonal peaks.
- **Products** — catalogue and per-category price bands.
- **Currency**, server host/port.

After changing data-related settings, re-run `uv run seed.py`. Then restart the
server and reconnect the connector.

---

## 8. Local testing & dev loop

**Smoke test** — verifies tools, the data layer, the UI resource mimeType, and
the `_meta.ui` linkage:

```bash
uv run server.py                 # terminal 1
uv run tests/smoke_client.py     # terminal 2  → "22 passed, 0 failed"
```

**MCP Inspector** — drive the server and watch raw protocol messages:

```bash
npx @modelcontextprotocol/inspector
# Transport: Streamable HTTP   URL: http://localhost:8000/mcp
```

**Editing the UI.** The `ui://` resource URI embeds a content hash of the UI
files (`ui://sales/dashboard-<hash>`). Claude caches UI resources by URI, so:

1. Edit `src/sales_dashboard/ui/*` → the hash (and URI) changes automatically.
2. Restart the server.
3. **Reconnect the connector** so Claude re-lists the tool and fetches the new URI.

The app logs every message it sends/receives to the browser console as
`[mcp-app] ⇒ host` / `⇐ host` — invaluable when debugging the handshake.

---

## 9. Troubleshooting

| Symptom | Cause & fix |
|---------|-------------|
| **“Session not found” (-32600)** | The server was restarted; Claude holds a stale session. **Reconnect the connector.** |
| **`405` on a GET to `/mcp`** | You set `MCP_STATELESS=1`. Claude needs the stateful GET SSE stream — leave stateless **off** (default). |
| **App card says “Unable to reach …”, no iframe** | Usually the UI resource validation. This build's `_meta.ui` is an object and the mimeType is `text/html;profile=mcp-app` (correct). Re-add the connector; check the server is reachable (`curl https://…/mcp` returns MCP JSON, not 404). |
| **Iframe mounts but spins forever** | The view must send `ui/notifications/size-changed`; this build does. If you forked the bridge, ensure it reports size after `initialized`. |
| **Renders but not interactive / perpetual spinner overlay** | An always-on overlay can cover the UI and eat clicks. This build hides overlays via `[hidden]{display:none!important}`. |
| **UI edits don't show up** | Claude cached the old resource. The URI auto-busts on change — just **restart + reconnect**. |
| **Charts blank** | Shouldn't happen (inline SVG, no CDN). If you add a CDN lib, allow its origin via `AppConfig(csp=ResourceCSP(resource_domains=[...]))`. |
| **`cloudflared` not found** | Install it (see [§1](#1-prerequisites)). |

Want to see the real protocol traffic? Open the host devtools console and watch
the `[mcp-app]` logs; the handshake should read `ui/initialize` → `result` →
`initialized` → `size-changed`.

---

## 10. Project layout

```
seed.py                      entrypoint → builds the SQLite DB
server.py                    entrypoint → runs the MCP server
src/sales_dashboard/
  config.py                  ⭐ CONFIG block — theme / date range / volume / regions
  db.py                      sqlite helpers
  queries.py                 one SQL function per tool
  seed.py                    deterministic data generator
  server.py                  FastMCP: tools + ui:// resource; assembles the HTML
  ui/
    dashboard.html           layout
    dashboard.css            light-neutral + indigo theme
    bridge.js                SEP-1865 postMessage bridge (handshake, size, tool calls)
    charts.js                inline-SVG line + bar charts
    app.js                   filter wiring → live tool calls → re-render
scripts/
  run_server.sh              start server (host/port via env)
  tunnel_quick.sh            Option A: ephemeral quick tunnel
  tunnel_named.sh            Option B: stable named tunnel
tests/
  smoke_client.py            verifies tools, data, mimeType, _meta linkage
db/                          gitignored; holds sales.db
DEMO.md                      5-step live-demo script
```

---

## 11. Pinned versions

Verified working (from `uv pip list`):

| Package | Version |
|---------|---------|
| Python | 3.13 |
| fastmcp | 3.4.2 |
| mcp | 1.27.2 |
| pydantic | 2.13.4 |
| starlette | 1.3.1 |
| uvicorn | 0.49.0 |

MCP Apps is young and moving fast; this targets spec `2026-01-26`. The
`bridge.js` postMessage layer is isolated in one file so it can be adapted if a
host's behavior changes.
