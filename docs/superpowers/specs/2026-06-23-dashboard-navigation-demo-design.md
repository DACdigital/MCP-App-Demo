# Dashboard navigation demo — design

- **Date:** 2026-06-23
- **Status:** approved (brainstorm)
- **Branch:** `feat/dashboard-navigation-demo`

## Goal

Make the MCP App demonstrably a real SPA — client-side navigation, per-view
**lazy** data fetch via tool calls, and live iframe **resize** — so a developer
audience *sees* the mechanics. Restructure the single-scroll sales dashboard into
four navigable views and surface the protocol activity in a toggleable dev readout.

## Non-goals

- No new server tools — every granular tool already exists and is currently dead.
- No transport/protocol change (`server.py` untouched).
- No JS unit-test harness — the codebase has none; validate live.
- Deck changes deferred until the app works + live smoke passes.

## Views

A tab bar. Date-range + region filters stay **global** in the header.

| Tab | Content | Backing tool(s) | Height |
|---|---|---|---|
| **Overview** | KPI cards + revenue-by-month line + revenue-by-region bars | `get_sales_summary`, `sales_by_month`, `sales_by_region` | medium |
| **Products** | top-products ranked list | `top_products` | short |
| **Reps** | rep leaderboard | `sales_by_rep` | short/med |
| **Orders** | searchable + sortable orders table | `list_orders` | **tall** |

Products↔Orders is the dramatic resize. Nothing is removed — today's single scroll
is reorganized into four views.

## Data flow (per-view lazy fetch)

- **Open:** Overview paints instantly from `window.__INITIAL__` (zero round-trip,
  as today). `open_sales_dashboard` still returns the bundle.
- **First visit to a non-Overview tab:** spinner → that view's **own tool fires**
  → result cached, keyed by filter signature `${from}|${to}|${region}`.
- **Filter change:** invalidate caches; refetch the **active** view immediately;
  others refetch on next visit.
- **Overview on filter change:** calls its three granular tools (not the bundle).
- Net: the audience sees the bundle (`open_sales_dashboard` at launch) **and**
  granular per-view calls as they navigate / change filters.

## Navigation

- Tab buttons + **hash routing** (`#overview` | `#products` | `#reps` | `#orders`).
  Route on initial load and on `hashchange`; back/forward works → visible proof of
  client-side routing in one HTML doc.
- Inactive views carry the `hidden` attribute → `display:none` (existing CSS rule
  `[hidden]{display:none!important}`) → zero height contribution.

## Resize

Already implemented — `bridge.js` `setupSizeReporting` (`ResizeObserver` →
`ui/notifications/size-changed`). A view swap changes document height → the host
reflows. **No new resize code.**

## Dev readout (toggleable, default off)

- Opened by a small, subtle `</> dev` pill (always visible) **and** the `D` key.
- Collapsible panel; two interleaved, timestamped streams, newest-first, ~50-line cap:
  - tool calls: `→ tools/call <name> {args}` then `← <n> rows · <ms>`
  - size events: `⤢ size-changed WxH → WxH`
- `bridge.js` gains one isolated hook — `onActivity(fn)` — emitted on each tool call
  (start/end + ms via `performance.now()`) and each `size-changed`. The readout
  subscribes. Bridge stays transport-only and swappable.
- Opening the panel changes height → triggers a resize (intentional bonus demo).

## Components / boundaries

- **bridge.js** — transport only; adds the `onActivity` emitter. No app logic.
- **app.js**
  - router (hash ↔ active view)
  - per-view data cache + filter-signature invalidation
  - per-view fetch+render functions (reuse existing `renderKpis`, `Charts.line`/
    `Charts.bars`, `rankedList`, `renderOrders`)
  - readout module (subscribe to `onActivity`, render lines, toggle via pill + `D`)
- **dashboard.html** — tab bar; four view containers; readout panel + pill.
- **dashboard.css** — tab styles (gradient active tab), view show/hide, readout panel.

## Error handling

- Per-view fetch failure: existing `showError` banner; the view keeps its empty/
  error state. A **failed fetch is not cached** → revisiting retries.
- Bridge RPC timeout (existing 20s) → error banner.
- Readout subscriber is wrapped so it can never throw into the app flow.

## Testing / acceptance

- **Python:** unchanged → existing suite (~97%) stays green; run it as a regression gate.
- **UI:** no JS unit harness (consistent with existing `app.js`/`bridge.js`/`charts.js`).
  Validate **live**: server + `cloudflared` tunnel, open in Claude, then confirm:
  - lazy fetch per view (spinner + readout shows the correct tool),
  - cache (no refetch on revisit, same filters),
  - filter-change invalidation (active view refetches),
  - resize (readout shows W×H change + Claude reflows around it),
  - hash back/forward,
  - readout toggle (pill + `D`).
- Optional thin integration test only if a gap exists vs the existing data-tool
  tests: assert each backing tool returns the keys its view reads.

## Risks

- **Hidden-view height:** confirm inactive (`display:none`) views report 0 height to
  `setupSizeReporting`. Verify in the live smoke.
- **Hash routing in a sandboxed iframe:** same-document hash changes are allowed;
  confirm the host doesn't intercept them.
