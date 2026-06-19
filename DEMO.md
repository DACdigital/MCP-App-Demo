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

In a session, type **"Open the sales dashboard."** It renders inline — KPI cards,
revenue-by-month line, revenue-by-region bars, top products, rep leaderboard, and
the orders table, populated from the seeded database on first paint.

### 4. Show it's genuinely interactive

- **Click the "NA" bar** → the dashboard re-queries and filters to North America.
- **Pick "12M"** → the line chart and totals update for the trailing year.
- **Click a top product** → the orders table filters via a live `list_orders` call.

Each is a real MCP tool call over the SEP-1865 channel. Open the host devtools to
see `[mcp-app] ⇐ host` traffic.

> Closing line: *"The server is on my laptop; Claude reached it over an HTTPS
> tunnel, rendered my own `ui://` resource in a sandboxed iframe, and every click
> round-trips to my SQLite-backed tools."*

---

**Fallback if rendering misbehaves:** run a bare local server (`uv run server.py`),
open the MCP Inspector (`npx @modelcontextprotocol/inspector`, Streamable HTTP →
`http://localhost:8000/mcp`), call `open_sales_dashboard`, and demo the tools
directly (see README → Troubleshooting).
