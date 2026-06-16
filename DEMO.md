# Live demo — 5 steps

A tight script for presenting the dashboard inside Claude Cowork.

**Before the room:** run `uv sync && uv run seed.py` once so the DB exists.

---

### 1. Start the server (terminal 1)

```bash
./scripts/run_server.sh
```

→ serving `http://0.0.0.0:8000/mcp`. Leave it running.

### 2. Open the public tunnel (terminal 2)

```bash
./scripts/tunnel_quick.sh
```

Copy the printed **CONNECTOR URL** (`https://<random>.trycloudflare.com/mcp`).
*(For a stable URL on your own domain, use `./scripts/tunnel_named.sh` →
`https://mcp-demo.rdck.eu/mcp`.)*

### 3. Add the connector in Claude

**Settings → Connectors → Add custom connector** → paste the `…/mcp` URL → save →
enable it for **Cowork**. (Do this once; it persists for named tunnels.)

### 4. Open the dashboard in Cowork

In a Cowork session, type:

> **“Open the sales dashboard.”**

The dashboard renders inline — KPI cards, revenue-by-month line, revenue-by-region
bars, top products, rep leaderboard, and the orders table — populated from the
seeded database on first paint.

### 5. Show it's genuinely interactive

- **Click the “NA” bar** → the whole dashboard re-queries and filters to North
  America (watch the KPIs and deltas change).
- **Pick “12M”** in the date presets → the line chart and totals update for the
  trailing year.
- **Click a top product** (e.g. *Core Platform*) → the orders table filters to
  that product via a live `list_orders` call.
- Each of these is a real MCP tool call over the SEP-1865 channel — not a canned
  view. (Open the host devtools to see `[mcp-app] ⇐ host` traffic if you want to
  prove it.)

> Closing line: *“The server is on my laptop; Cowork reached it over an HTTPS
> tunnel, rendered my own `ui://` resource in a sandboxed iframe, and every click
> round-trips to my SQLite-backed tools.”*

---

**Fallback if rendering misbehaves:** open the MCP Inspector
(`npx @modelcontextprotocol/inspector`, Streamable HTTP → `http://localhost:8000/mcp`),
call `open_sales_dashboard`, and demo the tools directly while you diagnose the
host (see README §9).
