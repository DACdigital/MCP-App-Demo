# Interactive Sales Dashboard — an MCP App for Claude Cowork

A polished, **clickable** sales-analytics dashboard that renders **inline inside
Claude Cowork** via the MCP Apps extension (SEP-1865, the `ui://` resource
pattern), served by a local Python MCP server. Pick a date range or click a
region and the charts/table re-query live data and re-render — it is not a
screenshot.

- **Server:** [FastMCP](https://gofastmcp.com) standalone with native MCP Apps
  support, streamable-HTTP transport.
- **Data:** stdlib `sqlite3`, seeded deterministically (~4,500 orders / 24 months).
- **UI:** one self-contained HTML doc (inline CSS/JS, **inline-SVG charts** — no
  CDN), driven over the SEP-1865 `postMessage` channel.
- **Reach:** Cloudflare tunnel → add as a custom remote connector in Claude.

![dashboard](docs/dashboard.png)

> The image above is the real seeded data rendered by `server.py`.

---

## 1. Prerequisites

| Tool | Why | Install |
|------|-----|---------|
| [uv](https://docs.astral.sh/uv/) | the **only** package/env manager used here | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Python ≥ 3.13 | runtime (uv can fetch it) | `uv python install 3.13` |
| [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) | public HTTPS tunnel to your laptop | `brew install cloudflared` |
| Claude with **Cowork + custom connectors** | renders the MCP App | — |

No `pip`/`poetry`/`conda`, no database server.

## 2. Quick start

```bash
uv sync            # create the venv + install fastmcp[apps] (pinned below)
uv run seed.py     # build db/sales.db (deterministic; safe to re-run)
uv run server.py   # serve http://0.0.0.0:8000/mcp
```

That's the full acceptance path: `uv sync && uv run seed.py && uv run server.py`.

## 3. Project layout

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
    dashboard.html           layout (inlining markers)
    dashboard.css            light-neutral + indigo theme
    bridge.js                SEP-1865 postMessage bridge (isolated, swappable)
    charts.js                inline-SVG line + bar charts
    app.js                   filter wiring → live tool calls → re-render
scripts/
  run_server.sh              start server (host/port via env)
  tunnel_quick.sh            Option A: ephemeral quick tunnel
  tunnel_named.sh            Option B: stable named tunnel (mcp-demo.rdck.eu)
tests/
  smoke_client.py            verifies tools, data, mimeType, _meta linkage
db/                          gitignored; holds sales.db
```

## 4. How the MCP App is wired (verified against the live spec)

Built to **SEP-1865, spec version `2026-01-26`** — confirmed against the
installed `fastmcp` 3.4.2, not training data:

- **UI resource** `ui://sales/dashboard` is registered with
  `@mcp.resource(uri, app=True)` → served with mimeType **`text/html;profile=mcp-app`**.
- **Tool → UI linkage:** `@mcp.tool(app=AppConfig(resource_uri="ui://sales/dashboard", visibility=["model"]))`
  → emits `_meta.ui = {"resourceUri": …, "visibility": […]}`.
- **Data tools** are `visibility:["model","app"]` so both the model and the app
  (the iframe) can call them.
- **First paint, zero round-trip:** the resource HTML embeds default-range data
  as `window.__INITIAL__`.
- **Live updates:** `bridge.js` performs the `ui/initialize` handshake then sends
  `tools/call` and awaits `ui/notifications/tool-result`. A region/date change
  fires one `get_dashboard_data` call; a product click fires `list_orders`.

### Tools

| Tool | Returns | Visibility |
|------|---------|-----------|
| `get_sales_summary` | KPIs + period-over-period deltas | model, app |
| `sales_by_month` | monthly revenue series | model, app |
| `sales_by_region` | revenue per region | model, app |
| `top_products` | ranked products | model, app |
| `sales_by_rep` | rep leaderboard | model, app |
| `list_orders` | order rows (filter/sort) | model, app |
| `get_dashboard_data` | **all of the above bundled** (one round-trip) | model, app |
| `open_sales_dashboard` | opens the dashboard MCP App | model |

## 5. Local testing (before any tunnel)

**Smoke test** — start the server, then in another terminal:

```bash
uv run server.py                 # terminal 1
uv run tests/smoke_client.py     # terminal 2
```

It lists tools, calls each, reads the `ui://` resource, and asserts the
mimeType is `text/html;profile=mcp-app` and that `open_sales_dashboard` carries
`_meta.ui.resourceUri`. Override the target with `MCP_URL=…`.

**MCP Inspector** — drive the server interactively and watch the raw messages:

```bash
npx @modelcontextprotocol/inspector
# Transport: Streamable HTTP   URL: http://localhost:8000/mcp
```

In the Inspector you can list tools, call `open_sales_dashboard` to render the
app, and confirm the resource's mimeType + the tool's `_meta`. The dashboard's
`bridge.js` logs every inbound message to the devtools console
(`[mcp-app] ⇐ host: …`) — use that to confirm the host's real `postMessage`
shape.

## 6. Reachability: expose your laptop over HTTPS

Cowork runs in a sandboxed VM and **cannot reach `localhost`** — the server must
be public over HTTPS. Keep `uv run server.py` running, then open a tunnel.

### Option A — quick tunnel (zero config, ephemeral)

```bash
./scripts/tunnel_quick.sh
```

It runs `cloudflared tunnel --url http://localhost:8000`, then prints:

```
  CONNECTOR URL — paste this into Claude → Add custom connector:
      https://<random>.trycloudflare.com/mcp
```

The URL changes every run. Great for a live demo.

### Option B — stable named tunnel (your domain)

One-time setup (needs a browser login):

```bash
cloudflared tunnel login
cloudflared tunnel create mcp-demo
cloudflared tunnel route dns mcp-demo mcp-demo.rdck.eu
```

Then, any time:

```bash
./scripts/tunnel_named.sh        # → https://mcp-demo.rdck.eu/mcp
```

Override names with `TUNNEL_NAME` / `TUNNEL_HOSTNAME` env vars.

## 7. Add as a custom connector in Claude, then use in Cowork

1. **Claude → Settings → Connectors → Add custom connector.**
2. Paste the HTTPS `…/mcp` URL from your tunnel. Save.
3. Enable the connector for **Cowork**.
4. In a Cowork session: *“Open the sales dashboard”* (or *“…for EMEA”*).
   Claude calls `open_sales_dashboard` and the dashboard renders inline.
5. Click a region bar / change the date range → widgets live-update.

## 8. Reskinning

Everything tweakable lives in the **CONFIG block** at the top of
`src/sales_dashboard/config.py`: theme colors, date range + volume, regions
(name / weight / seasonal peak), product catalogue + price bands, currency,
server host/port. Change values, re-run `uv run seed.py`, restart the server.

## 9. Troubleshooting

- **Dashboard renders but charts are blank:** would be CSP — but this build uses
  **inline SVG and inline scripts only** (allowed by the default sandbox CSP), so
  it shouldn't happen. If you add a CDN chart lib, allowlist its origin via
  `AppConfig(csp=ResourceCSP(resource_domains=[...]))`.
- **Filters spin forever / “Could not load data”:** the iframe's `tools/call`
  isn't being answered. Open devtools in the host, watch the `[mcp-app] ⇐ host`
  logs, and compare the message shape to what `bridge.js` expects. The bridge is
  isolated in one file precisely so you can adapt it to a host that deviates from
  the spec. Also confirm the data tools have `visibility` including `"app"`.
- **Connector added but no tools show:** check the URL ends in `/mcp`; confirm
  `uv run server.py` is still running and the tunnel is up (`curl https://…/mcp`
  should return an MCP error JSON, not a 404).
- **“Session not found” (-32600) after restarting the server:** the server uses
  stateful HTTP (required — see next item), so its in-memory session dies on
  restart while the host still holds the old session id. **Reconnect the
  connector** (disable/enable or remove/re-add) after every server restart.
- **`405 Method Not Allowed` on a GET to `/mcp`:** you're running stateless
  (`MCP_STATELESS=1`). claude.ai opens a **GET SSE** stream for server→client
  messages, which stateless mode rejects. Leave stateless **off** (the default).
- **App devtools logs:** the dashboard logs `[mcp-app] ⇒ host` / `⇐ host` for
  every message via `console.log`. Open the host's devtools console to watch the
  handshake (`ui/initialize` → `ui/notifications/initialized`) and tool calls.
- **App card shows “Unable to reach …”, no iframe, and NO `[mcp-app]` logs:**
  the host never mounted the iframe, so our JS never ran (not CSP, not the
  bridge). This matches a **known open Anthropic bug** — MCP App iframes don't
  render in **Cowork's third-party connector path** (`deploymentMode:"3p"`),
  even though the MCP negotiation is correct
  ([claude-ai-mcp#236](https://github.com/anthropics/claude-ai-mcp/issues/236),
  [ext-apps#671](https://github.com/modelcontextprotocol/ext-apps/issues/671)).
  **Test:** open the dashboard from a **regular claude.ai chat** or **Claude
  Desktop** (first-party path) instead of Cowork. If it renders there, the server
  is fine and the Cowork limitation is host-side. This server's return shape is
  spec-correct (definition-only `_meta.ui.resourceUri`; the official ext-apps
  example returns text-only results too) — do **not** add an embedded resource
  or result `_meta` to "fix" rendering; that is not how SEP-1865 works.
- **Render gate:** if even a trivial app won't render in Cowork, the issue is
  host-side (connector/transport), not this code — verify with the Inspector
  first.
- **`cloudflared` not found:** install it (table in §1).
- **UI changes don't show up in Claude (stale app):** claude.ai prefetches and
  **caches the `ui://` resource by URI**. This server content-hashes the UI files
  into the resource URI (`ui://sales/dashboard-<hash>`), so any HTML/CSS/JS change
  produces a new URI and busts the cache automatically — but you must **reconnect
  the connector** afterward so Claude re-lists the tool and picks up the new URI.

## 10. Pinned versions (verified `uv pip list`, 2026-06-16)

| Package | Version |
|---------|---------|
| Python | 3.13.5 |
| fastmcp | 3.4.2 |
| fastmcp-slim | 3.4.2 |
| mcp | 1.27.2 |
| prefab-ui | 0.20.2 |
| pydantic | 2.13.4 |
| starlette | 1.3.1 |
| uvicorn | 0.49.0 |

### Version-sensitive notes

- The MCP Apps spec is young (MVP, dated `2026-01-26`). Two shapes exist in the
  wild: the Nov-2025 blog used `text/html+mcp` + a flat `ui/resourceUri`; the
  current spec (and `fastmcp` 3.4.2) use **`text/html;profile=mcp-app`** + the
  nested **`_meta.ui`** object. This project follows the spec.
- `prefab-ui` is pulled in by `fastmcp[apps]` but **unused** here (we use the
  custom-HTML path). If you adopt Prefab UI components, pin it explicitly.
- A given host (Claude Cowork) may lag or lead the spec. `bridge.js` is isolated
  so its message shapes can be adjusted without touching the rest of the app.
