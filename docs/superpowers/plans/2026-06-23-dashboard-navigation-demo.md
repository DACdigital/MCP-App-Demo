# Dashboard Navigation Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the single-scroll sales dashboard into a four-view SPA (Overview / Products / Reps / Orders) with hash routing, per-view lazy tool fetches, visible iframe resize, and a toggleable dev readout — so a developer audience *sees* the MCP App mechanics.

**Architecture:** Pure UI change. The four granular data tools already exist server-side but are unused by the UI; each view now lazy-fetches its own tool on first visit (cached per filter signature), while Overview paints instantly from embedded `__INITIAL__`. `bridge.js` gains one isolated `onActivity` hook that the readout subscribes to. `server.py` is untouched (the content-hash `ui://` URI auto-busts when the UI files change).

**Tech Stack:** FastMCP 3.4.2 (Python), vanilla browser JS (no framework, no JS test runner), SQLite. Tests are Python/pytest only.

**TDD adaptation (agreed in the spec):** The browser JS has *no unit-test harness* and we are not adding one. So:
- **Python-observable** behaviour (assembled HTML structure, tool→view data contracts) → strict TDD: write the failing test, watch it fail, implement, watch it pass, commit.
- **Browser-only** behaviour (routing, lazy fetch, resize, readout) → implement, then **live-verify** against a running server in Claude using the explicit checklists in each task, then commit.

**Reference spec:** `docs/superpowers/specs/2026-06-23-dashboard-navigation-demo-design.md`

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `tests/unit/test_ui_assembly.py` | Modify | Assert assembled HTML has the 4 tabs/views + dev-readout DOM + bridge `onActivity` hook |
| `tests/integration/test_tools.py` | Modify | Guard each view's backing-tool data contract (keys the UI reads) |
| `src/sales_dashboard/ui/dashboard.html` | Modify | Add tab bar, wrap sections into 4 view containers, add readout markup |
| `src/sales_dashboard/ui/dashboard.css` | Modify | Tab styles (gradient active tab), `.view` show/hide, readout panel |
| `src/sales_dashboard/ui/bridge.js` | Modify | Add `onActivity` emitter around tool calls + size events |
| `src/sales_dashboard/ui/app.js` | Modify (rewrite core) | Hash router, per-view lazy fetch + cache, per-view renderers, readout wiring |
| `src/sales_dashboard/server.py` | **No change** | (all tools exist; URI auto-busts on UI edit) |

---

### Task 1: Failing tests for the new HTML structure

**Files:**
- Test: `tests/unit/test_ui_assembly.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/unit/test_ui_assembly.py`:

```python
def test_dashboard_renders_four_view_tabs():
    html = server.build_dashboard_html()
    for view in ("overview", "products", "reps", "orders"):
        assert f'data-view="{view}"' in html, f"missing tab for {view}"
        assert f'id="view-{view}"' in html, f"missing container for {view}"


def test_dashboard_includes_dev_readout():
    html = server.build_dashboard_html()
    assert 'id="dev-readout"' in html
    assert 'id="dev-pill"' in html
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_ui_assembly.py -q`
Expected: FAIL — `assert 'data-view="overview"' in html` is False (markup not added yet).

- [ ] **Step 3: Commit the failing tests**

```bash
git add tests/unit/test_ui_assembly.py
git commit -m "test: assert dashboard renders four view tabs + dev readout"
```

---

### Task 2: Restructure `dashboard.html` into tabs + views + readout

**Files:**
- Modify: `src/sales_dashboard/ui/dashboard.html`

- [ ] **Step 1: Replace the body content**

In `src/sales_dashboard/ui/dashboard.html`, the `<header class="topbar">…</header>` block (the brand + global filter controls) and the `<div class="brand-rule">` stay exactly as they are. Replace **everything from `<div class="chips" id="chips"></div>` down to the closing `</div>` of `#app`** (i.e. the old chips + `kpis` + `charts` + `panels` + `orders-card` + loading/error/footer) with this structure:

```html
  <nav class="tabs" id="tabs" role="tablist">
    <button class="tab active" data-view="overview" type="button" role="tab">Overview</button>
    <button class="tab" data-view="products" type="button" role="tab">Products</button>
    <button class="tab" data-view="reps" type="button" role="tab">Reps</button>
    <button class="tab" data-view="orders" type="button" role="tab">Orders</button>
  </nav>

  <div class="chips" id="chips"></div>

  <!-- ── Overview ─────────────────────────────────────────── -->
  <section class="view" id="view-overview">
    <section class="kpis" id="kpis">
      <div class="card kpi" id="kpi-revenue"><div class="kpi-label">Revenue</div><div class="kpi-value">—</div><div class="kpi-delta"></div></div>
      <div class="card kpi" id="kpi-orders"><div class="kpi-label">Orders</div><div class="kpi-value">—</div><div class="kpi-delta"></div></div>
      <div class="card kpi" id="kpi-aov"><div class="kpi-label">Avg order value</div><div class="kpi-value">—</div><div class="kpi-delta"></div></div>
      <div class="card kpi" id="kpi-units"><div class="kpi-label">Units</div><div class="kpi-value">—</div><div class="kpi-delta"></div></div>
    </section>
    <section class="charts">
      <div class="card chart-card">
        <div class="card-head"><h2>Revenue by month</h2></div>
        <div class="chart" id="chart-month"></div>
      </div>
      <div class="card chart-card">
        <div class="card-head"><h2>Revenue by region</h2><span class="hint">click a bar to filter</span></div>
        <div class="chart" id="chart-region"></div>
      </div>
    </section>
  </section>

  <!-- ── Products ─────────────────────────────────────────── -->
  <section class="view" id="view-products" hidden>
    <div class="card">
      <div class="card-head"><h2>Top products</h2><span class="hint">click to filter orders</span></div>
      <div class="ranked" id="top-products"></div>
    </div>
  </section>

  <!-- ── Reps ─────────────────────────────────────────────── -->
  <section class="view" id="view-reps" hidden>
    <div class="card">
      <div class="card-head"><h2>Rep leaderboard</h2></div>
      <div class="ranked" id="rep-board"></div>
    </div>
  </section>

  <!-- ── Orders ───────────────────────────────────────────── -->
  <section class="view" id="view-orders" hidden>
    <section class="card orders-card">
      <div class="card-head">
        <h2>Orders</h2>
        <input type="search" id="orders-search" placeholder="Search customer, rep, region…">
      </div>
      <div class="table-wrap">
        <table id="orders-table">
          <thead>
            <tr>
              <th data-key="date" class="sortable">Date</th>
              <th data-key="customer" class="sortable">Customer</th>
              <th data-key="region" class="sortable">Region</th>
              <th data-key="rep" class="sortable">Rep</th>
              <th data-key="units" class="sortable num">Units</th>
              <th data-key="total" class="sortable num">Total</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
        <div class="empty" id="orders-empty" hidden>No orders match the current filters.</div>
      </div>
    </section>
  </section>

  <div class="loading" id="loading" hidden><div class="spinner"></div></div>
  <div class="error-banner" id="error" hidden></div>
  <footer class="appfoot"><span class="foot-dot" aria-hidden="true"></span> Sales Dashboard · built by <strong>dac.digital</strong></footer>
</div>

<button class="dev-pill" id="dev-pill" type="button" title="Toggle dev readout (D)">&lt;/&gt; dev</button>
<aside class="dev-readout" id="dev-readout" hidden aria-live="polite">
  <div class="ro-head">Activity <span class="ro-hint">tool calls + resize · press D</span></div>
  <div class="ro-log" id="ro-log"></div>
</aside>
```

> Note: the `</div>` that closes `#app` is included above (right before `<button class="dev-pill">`), so the pill + readout are **siblings of `#app`**, not inside it. Keep the existing `<script>` block (the one with `window.__CONFIG__` / `__INITIAL__` and the four `<script>` includes) exactly as-is, after the readout markup.

- [ ] **Step 2: Run the structural tests to verify they pass**

Run: `uv run pytest tests/unit/test_ui_assembly.py -q`
Expected: PASS (all 4 tests, including the two from Task 1).

- [ ] **Step 3: Commit**

```bash
git add src/sales_dashboard/ui/dashboard.html
git commit -m "feat(ui): tab bar + four view containers + dev readout markup"
```

---

### Task 3: Add tab / view / readout CSS

**Files:**
- Modify: `src/sales_dashboard/ui/dashboard.css`

- [ ] **Step 1: Append the styles**

Append to the end of `src/sales_dashboard/ui/dashboard.css`:

```css
/* ── Tabs / views ────────────────────────────────────────── */
.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border); }
.tab {
  font: inherit; font-size: 13px; font-weight: 600; color: var(--muted);
  background: transparent; border: 0; padding: 9px 15px 11px;
  border-radius: 9px 9px 0 0; cursor: pointer; position: relative;
  transition: color .15s;
}
.tab:hover { color: var(--text); }
.tab.active { color: var(--accent); }
.tab.active::after {
  content: ""; position: absolute; left: 11px; right: 11px; bottom: -1px; height: 3px;
  border-radius: 3px 3px 0 0;
  background: linear-gradient(90deg, var(--grad-from), var(--grad-to));
}
.view { display: flex; flex-direction: column; gap: 16px; }

/* ── Dev readout (toggleable) ────────────────────────────── */
.dev-pill {
  position: fixed; right: 16px; bottom: 16px; z-index: 40;
  font: inherit; font-size: 11px; font-weight: 600;
  font-family: ui-monospace, Menlo, Consolas, monospace;
  color: var(--muted); background: var(--surface); border: 1px solid var(--border);
  border-radius: 999px; padding: 6px 12px; cursor: pointer;
  box-shadow: 0 4px 14px -6px rgba(45, 45, 45, 0.3);
}
.dev-pill:hover { color: var(--accent); border-color: var(--accent); }
.dev-readout {
  position: fixed; right: 16px; bottom: 54px; z-index: 40;
  width: min(440px, 92vw); max-height: 46vh; overflow: auto;
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 12px; box-shadow: 0 14px 40px -12px rgba(45, 45, 45, 0.4);
  padding: 11px 13px;
}
.ro-head {
  display: flex; justify-content: space-between; gap: 8px; align-items: baseline;
  font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em;
  color: var(--muted); margin-bottom: 9px;
}
.ro-hint { font-weight: 500; text-transform: none; letter-spacing: 0; }
.ro-log { display: flex; flex-direction: column; gap: 3px;
  font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 11.5px; line-height: 1.5; }
.ro-line { white-space: pre-wrap; overflow-wrap: anywhere; }
.ro-t { color: var(--muted); opacity: 0.7; }
.ro-call { color: var(--text); }
.ro-ok { color: var(--positive); }
.ro-err { color: var(--negative); }
.ro-size { color: var(--accent); font-weight: 600; }
```

- [ ] **Step 2: Verify the HTML still assembles cleanly**

Run: `uv run pytest tests/unit/test_ui_assembly.py -q`
Expected: PASS (no leftover `/*__` markers; CSS just got longer).

- [ ] **Step 3: Commit**

```bash
git add src/sales_dashboard/ui/dashboard.css
git commit -m "feat(ui): tab, view, and dev-readout styling"
```

---

### Task 4: Add the `onActivity` emitter to `bridge.js`

**Files:**
- Test: `tests/unit/test_ui_assembly.py` (append)
- Modify: `src/sales_dashboard/ui/bridge.js`

- [ ] **Step 1: Write the failing test**

Append to `tests/unit/test_ui_assembly.py`:

```python
def test_bridge_exposes_onActivity_hook():
    html = server.build_dashboard_html()
    assert "onActivity" in html  # readout subscribes to tool-call + size events
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run pytest tests/unit/test_ui_assembly.py::test_bridge_exposes_onActivity_hook -q`
Expected: FAIL — `onActivity` not in the bundle yet.

- [ ] **Step 3: Add the emitter to `bridge.js`**

3a. Inside the IIFE, just after the line `let ready = false;`, add:

```javascript
  let activity = null; // optional observer (the dev readout) for calls + size events
  function emit(ev) { if (activity) { try { activity(ev); } catch (_) { /* never break the bridge */ } } }
  function now() { return (window.performance && performance.now) ? performance.now() : 0; }
```

3b. Replace the whole `async function callTool(name, args) { … }` with:

```javascript
  async function callTool(name, args) {
    const t0 = now();
    emit({ kind: "call-start", name: name, args: args || {} });
    try {
      const result = await rpc("tools/call", { name: name, arguments: args || {} });
      const data = unwrap(result);
      emit({ kind: "call-end", name: name, ms: Math.round(now() - t0), result: data });
      return data;
    } catch (e) {
      emit({ kind: "call-error", name: name, ms: Math.round(now() - t0), error: e.message });
      throw e;
    }
  }
```

3c. Inside `setupSizeReporting`, in `measure()`, replace this block:

```javascript
        if (width !== lastW || height !== lastH) {
          lastW = width; lastH = height;
          sendSizeChanged(width, height);
        }
```

with:

```javascript
        if (width !== lastW || height !== lastH) {
          emit({ kind: "size", from: lastW + "×" + lastH, to: width + "×" + height });
          lastW = width; lastH = height;
          sendSizeChanged(width, height);
        }
```

3d. In the returned object (the `return { init, callTool, unwrap, … }` block), add this property (e.g. after `onSizeChanged`):

```javascript
    onActivity: (fn) => { activity = fn; },
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest tests/unit/test_ui_assembly.py -q`
Expected: PASS (all assembly tests).

- [ ] **Step 5: Commit**

```bash
git add tests/unit/test_ui_assembly.py src/sales_dashboard/ui/bridge.js
git commit -m "feat(ui): bridge onActivity hook for tool-call + resize events"
```

---

### Task 5: Rewrite `app.js` core — router + per-view lazy fetch

**Files:**
- Modify: `src/sales_dashboard/ui/app.js` (replace entire file)

This replaces `render()` / `refresh()` / `refreshOrders()` with a hash router, a per-view cache, `fetchView`/`renderView`/`ensureView`, and updated filter setters. All existing helper bodies (chips, KPI, ranked list, orders table, presets, controls) are preserved verbatim. The readout (`setupReadout`) is added in **Task 6** — it is intentionally absent here.

- [ ] **Step 1: Replace the entire contents of `src/sales_dashboard/ui/app.js`**

```javascript
/* Dashboard wiring: tabbed views → per-view live tool calls → re-render.
   Each non-Overview view lazy-fetches its OWN tool on first visit (cached per
   filter signature); Overview paints instantly from embedded __INITIAL__. */
(function () {
  "use strict";

  const CFG = window.__CONFIG__ || {};
  const $ = (sel) => document.querySelector(sel);
  const VIEWS = ["overview", "products", "reps", "orders"];

  // ── state ──────────────────────────────────────────────────────────────────
  const state = {
    date_from: CFG.defaultFrom,
    date_to: CFG.defaultTo,
    region: null,
    product: null,        // product filter applies to the orders view only
    sortKey: "date",
    sortDir: "desc",
    search: "",
  };
  let activeView = "overview";
  const cache = {};         // cache[view] = { sig, data }; only set on success
  let ordersCache = [];     // current order rows (client-side sort/search)

  // ── formatting ─────────────────────────────────────────────────────────────
  const fullMoney = new Intl.NumberFormat(undefined, {
    style: "currency", currency: CFG.currencyCode || "USD", maximumFractionDigits: 0,
  });
  const fmtInt = new Intl.NumberFormat();
  const money = (n) => (window.Charts ? window.Charts.money(n) : "$" + n);
  const fullMoneyStr = (n) => fullMoney.format(n || 0);

  function esc(s) {
    return String(s).replace(/[&<>"]/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  // fastmcp wraps list-returning tools as {result:[...]}; embedded __INITIAL__
  // arrives as bare arrays. Normalise both to a plain array.
  function asRows(r) {
    if (Array.isArray(r)) return r;
    if (r && Array.isArray(r.result)) return r.result;
    return [];
  }

  // ── filter chips (global) ────────────────────────────────────────────────
  function renderChips() {
    const wrap = $("#chips");
    wrap.innerHTML = "";
    const add = (label, onClear) => {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.append(label);
      const b = document.createElement("button");
      b.textContent = "×"; b.setAttribute("aria-label", "clear filter");
      b.addEventListener("click", onClear);
      chip.appendChild(b);
      wrap.appendChild(chip);
    };
    if (state.region) add("Region: " + state.region, () => setRegion(null));
    if (state.product) add("Product: " + state.product, () => setProduct(null));
  }

  // ── KPI cards ────────────────────────────────────────────────────────────
  function renderKpi(id, value, delta) {
    const card = document.getElementById(id);
    card.querySelector(".kpi-value").textContent = value;
    const d = card.querySelector(".kpi-delta");
    if (delta == null) { d.textContent = "—"; d.className = "kpi-delta flat"; return; }
    const up = delta > 0, flat = delta === 0;
    d.className = "kpi-delta " + (flat ? "flat" : up ? "up" : "down");
    d.textContent = (up ? "▲ +" : flat ? "■ " : "▼ ") + Math.abs(delta) + "% vs prev";
  }

  function renderKpis(s) {
    if (!s) return;
    const d = s.deltas || {};
    renderKpi("kpi-revenue", money(s.revenue), d.revenue);
    renderKpi("kpi-orders", fmtInt.format(s.orders), d.orders);
    renderKpi("kpi-aov", fullMoneyStr(s.aov), d.aov);
    renderKpi("kpi-units", fmtInt.format(s.units), d.units);
  }

  // ── ranked panels ──────────────────────────────────────────────────────────
  function rankedList(container, rows, opts) {
    container.innerHTML = "";
    if (!rows || !rows.length) {
      container.innerHTML = '<div class="empty">No data for this selection.</div>';
      return;
    }
    const max = Math.max(...rows.map((r) => r.revenue)) || 1;
    rows.forEach((r) => {
      const row = document.createElement("div");
      row.className = "rank-row" + (opts.onClick ? " clickable" : "") +
        (opts.selected && opts.selected(r) ? " selected" : "");
      const name = document.createElement("div");
      name.className = "rank-name"; name.textContent = opts.name(r);
      const sub = document.createElement("div");
      sub.className = "rank-sub"; sub.textContent = opts.sub(r);
      const val = document.createElement("div");
      val.className = "rank-value"; val.textContent = money(r.revenue);
      const bar = document.createElement("div");
      bar.className = "rank-bar";
      const fill = document.createElement("i");
      fill.style.width = (r.revenue / max * 100).toFixed(1) + "%";
      bar.appendChild(fill);
      const stack = document.createElement("div");
      stack.appendChild(name); stack.appendChild(sub);
      row.appendChild(stack); row.appendChild(val); row.appendChild(bar);
      if (opts.onClick) row.addEventListener("click", () => opts.onClick(r));
      container.appendChild(row);
    });
  }

  // ── orders table (client-side sort + search over loaded rows) ───────────────
  function renderOrders() {
    const tbody = $("#orders-table tbody");
    const q = state.search.trim().toLowerCase();
    let rows = ordersCache.slice();
    if (q) {
      rows = rows.filter((o) =>
        (o.customer + " " + o.rep + " " + o.region).toLowerCase().includes(q));
    }
    const dir = state.sortDir === "asc" ? 1 : -1;
    const k = state.sortKey;
    rows.sort((a, b) => {
      const av = a[k], bv = b[k];
      if (typeof av === "number") return (av - bv) * dir;
      return String(av).localeCompare(String(bv)) * dir;
    });

    tbody.innerHTML = "";
    $("#orders-empty").hidden = rows.length > 0;
    rows.forEach((o) => {
      const tr = document.createElement("tr");
      tr.innerHTML =
        `<td>${o.date}</td><td>${esc(o.customer)}</td><td>${esc(o.region)}</td>` +
        `<td>${esc(o.rep)}</td><td class="num">${fmtInt.format(o.units)}</td>` +
        `<td class="num">${fullMoneyStr(o.total)}</td>`;
      tbody.appendChild(tr);
    });

    document.querySelectorAll("th.sortable").forEach((th) => {
      const on = th.dataset.key === k;
      th.classList.toggle("sorted", on);
      th.classList.toggle("asc", on && state.sortDir === "asc");
    });
  }

  // ── per-view render (reuses the helpers above) ──────────────────────────────
  function renderView(view, data) {
    if (!data) return;
    if (view === "overview") {
      renderKpis(data.summary);
      window.Charts.line($("#chart-month"), data.by_month);
      window.Charts.bars($("#chart-region"), data.by_region, {
        selected: state.region,
        onSelect: (region) => setRegion(state.region === region ? null : region),
      });
    } else if (view === "products") {
      rankedList($("#top-products"), data.top_products, {
        name: (r) => r.product, sub: (r) => `${r.category} · ${fmtInt.format(r.units)} units`,
        onClick: (r) => setProduct(state.product === r.product ? null : r.product),
        selected: (r) => r.product === state.product,
      });
    } else if (view === "reps") {
      rankedList($("#rep-board"), data.by_rep, {
        name: (r) => r.rep, sub: (r) => `${r.region} · ${fmtInt.format(r.orders)} orders`,
      });
    } else if (view === "orders") {
      ordersCache = data.orders || [];
      renderOrders();
    }
  }

  // ── per-view fetch (each view calls its OWN tool) ───────────────────────────
  function filterSig() { return `${state.date_from}|${state.date_to}|${state.region}`; }

  async function fetchView(view) {
    const f = { date_from: state.date_from, date_to: state.date_to, region: state.region };
    if (view === "overview") {
      const [summary, byMonth, byRegion] = await Promise.all([
        MCPApp.callTool("get_sales_summary", f),
        MCPApp.callTool("sales_by_month", f),
        MCPApp.callTool("sales_by_region", { date_from: f.date_from, date_to: f.date_to }),
      ]);
      return { summary: summary, by_month: asRows(byMonth), by_region: asRows(byRegion) };
    }
    if (view === "products")
      return { top_products: asRows(await MCPApp.callTool("top_products", { ...f, limit: 8 })) };
    if (view === "reps")
      return { by_rep: asRows(await MCPApp.callTool("sales_by_rep", f)) };
    if (view === "orders")
      return { orders: asRows(await MCPApp.callTool("list_orders",
        { ...f, product: state.product, limit: 100, sort: "date_desc" })) };
    return {};
  }

  // ── loading / error ─────────────────────────────────────────────────────────
  let inflight = 0;
  function setLoading(on) {
    inflight += on ? 1 : -1;
    $("#loading").hidden = inflight <= 0;
  }
  function showError(msg) {
    const e = $("#error");
    e.textContent = "⚠ " + msg;
    e.hidden = false;
    clearTimeout(showError._t);
    showError._t = setTimeout(() => { e.hidden = true; }, 5000);
  }

  // ── ensure a view's data is present (cache-or-fetch), then render ───────────
  async function ensureView(view, opts) {
    const force = !!(opts && opts.force);
    const sig = filterSig();
    if (!force && cache[view] && cache[view].sig === sig) {
      renderView(view, cache[view].data);
      return;
    }
    setLoading(true);
    try {
      const data = await fetchView(view);
      // A newer filter change may have superseded this in-flight fetch (responses
      // can arrive out of order over a tunnel). Drop the stale result so we never
      // cache/paint rows under the wrong filter signature.
      if (sig !== filterSig()) return;
      cache[view] = { sig: sig, data: data }; // cache only on success
      renderView(view, data);
    } catch (e) {
      console.error(e);
      showError("Could not load " + view + ": " + e.message);
    } finally {
      setLoading(false);
    }
  }

  function invalidateAll() { VIEWS.forEach((v) => { delete cache[v]; }); }

  // ── routing (hash ↔ active view) ────────────────────────────────────────────
  function go(view) {
    if (!VIEWS.includes(view)) view = "overview";
    activeView = view;
    document.querySelectorAll(".tab").forEach((b) =>
      b.classList.toggle("active", b.dataset.view === view));
    VIEWS.forEach((v) => { document.getElementById("view-" + v).hidden = v !== view; });
    ensureView(view);
  }
  function routeFromHash() {
    const v = (location.hash || "#overview").slice(1);
    go(VIEWS.includes(v) ? v : "overview");
  }

  // ── filter setters ───────────────────────────────────────────────────────
  function updatePeriodLabel() {
    $("#period-label").textContent = `${state.date_from} → ${state.date_to}` +
      (state.region ? ` · ${state.region}` : " · all regions");
  }
  function onGlobalFilterChange() {
    syncControls(); renderChips(); updatePeriodLabel();
    invalidateAll();
    ensureView(activeView, { force: true });
  }
  function setRegion(region) { state.region = region; clearPreset(); onGlobalFilterChange(); }
  function setRange(from, to) { state.date_from = from; state.date_to = to; onGlobalFilterChange(); }
  function setProduct(product) {
    state.product = product;
    renderChips();
    delete cache.orders;                       // product affects only the orders view
    if (activeView === "orders") ensureView("orders", { force: true });
  }

  function applyPreset(months) {
    const max = CFG.bounds.max;
    if (!months) { setRange(CFG.bounds.min, max); return; }
    const d = new Date(max + "T00:00:00");
    d.setMonth(d.getMonth() - months);
    const from = d.toISOString().slice(0, 10);
    setRange(from < CFG.bounds.min ? CFG.bounds.min : from, max);
  }
  function clearPreset() {
    document.querySelectorAll("#presets button").forEach((b) => b.classList.remove("active"));
  }

  function syncControls() {
    $("#flt-from").value = state.date_from;
    $("#flt-to").value = state.date_to;
    $("#flt-region").value = state.region || "";
  }

  // ── control setup ──────────────────────────────────────────────────────────
  function buildControls() {
    const sel = $("#flt-region");
    sel.innerHTML = '<option value="">All regions</option>' +
      (CFG.regions || []).map((r) => `<option value="${r}">${r}</option>`).join("");
    const fromI = $("#flt-from"), toI = $("#flt-to");
    [fromI, toI].forEach((i) => { i.min = CFG.bounds.min; i.max = CFG.bounds.max; });

    sel.addEventListener("change", () => setRegion(sel.value || null));
    fromI.addEventListener("change", () => { clearPreset(); setRange(fromI.value, state.date_to); });
    toI.addEventListener("change", () => { clearPreset(); setRange(state.date_from, toI.value); });

    document.querySelectorAll("#presets button").forEach((b) => {
      b.addEventListener("click", () => {
        clearPreset(); b.classList.add("active");
        applyPreset(Number(b.dataset.months));
      });
    });

    // tab clicks drive the hash; routeFromHash() does the actual view switch
    document.querySelectorAll(".tab").forEach((b) =>
      b.addEventListener("click", () => { location.hash = "#" + b.dataset.view; }));

    $("#orders-search").addEventListener("input", (e) => { state.search = e.target.value; renderOrders(); });
    document.querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.dataset.key;
        if (state.sortKey === k) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        else { state.sortKey = k; state.sortDir = k === "date" || k === "total" || k === "units" ? "desc" : "asc"; }
        renderOrders();
      });
    });
  }

  // ── boot ───────────────────────────────────────────────────────────────────
  function boot() {
    console.log("[mcp-app] view booting; initial rows:",
      (window.__INITIAL__ && window.__INITIAL__.orders || []).length);
    buildControls();
    updatePeriodLabel();

    // Seed ONLY overview from embedded data → instant first paint, zero round-trip.
    // Products/Reps/Orders are intentionally NOT seeded so the first visit shows a
    // real lazy fetch (the whole point of the navigation demo).
    if (window.__INITIAL__) {
      cache.overview = { sig: filterSig(), data: {
        summary: window.__INITIAL__.summary,
        by_month: window.__INITIAL__.by_month,
        by_region: window.__INITIAL__.by_region,
      } };
    }

    // The host may push an open_sales_dashboard result (model opened it pre-filtered).
    MCPApp.onToolResult((params) => {
      const payload = MCPApp.unwrap(params);
      const data = payload && payload.data ? payload.data : payload;
      if (data && data.summary) {
        if (data.filters) {
          state.date_from = data.filters.date_from;
          state.date_to = data.filters.date_to;
          if (data.filters.region !== undefined) state.region = data.filters.region;
        }
        invalidateAll();
        cache.overview = { sig: filterSig(), data: {
          summary: data.summary, by_month: data.by_month, by_region: data.by_region } };
        syncControls(); renderChips(); updatePeriodLabel();
        location.hash = "#overview"; routeFromHash();
      }
    });

    MCPApp.onSizeChanged((p) => console.debug("[mcp-app] size:", p));
    window.addEventListener("hashchange", routeFromHash);
    routeFromHash();    // initial view (defaults to overview → instant from seed)
    MCPApp.init();
  }

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
```

- [ ] **Step 2: Confirm the suite still assembles + passes (no Python regressions)**

Run: `uv run pytest -q`
Expected: PASS. (UI JS isn't unit-tested; this just confirms the assembled HTML is still valid and nothing Python broke.)

- [ ] **Step 3: Live-verify navigation + lazy fetch + resize**

Start the server + tunnel, connect the connector in Claude (reconnect if it was already connected — stateful restart drops the session), open the dashboard, then confirm **all** of:

```
[ ] Lands on Overview, KPIs + both charts painted instantly (no spinner flash).
[ ] Clicking Products → brief spinner → top-products list appears.
[ ] Clicking Orders → spinner → tall table appears → the iframe GROWS (Claude reflows).
[ ] Clicking Products again → the iframe SHRINKS noticeably.
[ ] Revisiting a tab with unchanged filters → no spinner (served from cache).
[ ] Change the region (dropdown or a Revenue-by-region bar) → active view refetches;
    switching to another tab refetches it too (caches invalidated).
[ ] Clicking a product on Products sets a "Product: …" chip; switching to Orders
    shows that filter applied.
[ ] Browser back/forward (or hash edit) switches views — routing works.
```

Launch: `uv run mcp-apps serve` (prints the tunnel URL; requires `cloudflared`).

- [ ] **Step 4: Commit**

```bash
git add src/sales_dashboard/ui/app.js
git commit -m "feat(ui): hash router + per-view lazy fetch with per-filter cache"
```

---

### Task 6: Wire the dev readout into `app.js`

**Files:**
- Modify: `src/sales_dashboard/ui/app.js`

Depends on Task 4 (`MCPApp.onActivity`) and Task 2 (`#dev-pill` / `#dev-readout` DOM).

- [ ] **Step 1: Add the `setupReadout` function**

In `src/sales_dashboard/ui/app.js`, insert this function immediately **before** the `// ── boot ──` comment block:

```javascript
  // ── dev readout (toggleable; off by default) ────────────────────────────────
  function setupReadout() {
    const panel = $("#dev-readout"), log = $("#ro-log");
    const lines = []; const MAX = 50; let open = false;

    function paint() {
      log.innerHTML = lines.map((l) =>
        `<div class="ro-line ${l.cls}"><span class="ro-t">${l.t}</span> ${esc(l.text)}</div>`).join("");
    }
    function add(text, cls) {
      const t = new Date().toLocaleTimeString();
      lines.unshift({ t: t, text: text, cls: cls || "" });
      if (lines.length > MAX) lines.pop();
      if (open) paint();
    }
    function toggle(force) {
      open = force === undefined ? !open : !!force;
      panel.hidden = !open;
      if (open) paint();
    }
    function summarize(r) {
      if (Array.isArray(r)) return r.length + " rows";
      if (r && Array.isArray(r.result)) return r.result.length + " rows";
      if (r && typeof r === "object") return Object.keys(r).length + " fields";
      return String(r);
    }

    $("#dev-pill").addEventListener("click", () => toggle());
    document.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) || "";
      if ((e.key === "d" || e.key === "D") && !/^(INPUT|SELECT|TEXTAREA)$/.test(tag)) toggle();
    });

    MCPApp.onActivity((ev) => {
      if (ev.kind === "call-start") add("→ " + ev.name + " " + JSON.stringify(ev.args || {}), "ro-call");
      else if (ev.kind === "call-end") add("← " + ev.name + " · " + summarize(ev.result) + " · " + ev.ms + "ms", "ro-ok");
      else if (ev.kind === "call-error") add("✗ " + ev.name + ": " + ev.error, "ro-err");
      else if (ev.kind === "size") add("⤢ size-changed " + ev.from + " → " + ev.to, "ro-size");
    });
  }
```

- [ ] **Step 2: Call it from `boot()`**

In `boot()`, add `setupReadout();` immediately **before** the `MCPApp.init();` line:

```javascript
    window.addEventListener("hashchange", routeFromHash);
    routeFromHash();    // initial view (defaults to overview → instant from seed)
    setupReadout();
    MCPApp.init();
```

- [ ] **Step 3: Confirm no Python regression**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 4: Live-verify the readout**

With the server running + connector reconnected, open the dashboard and confirm:

```
[ ] A subtle "</> dev" pill sits at the bottom-right.
[ ] Clicking the pill (or pressing D) opens the readout panel; again closes it.
[ ] Pressing D while focused in the date/search/region field does NOT toggle it.
[ ] Navigating to Products logs:  → top_products {…}  then  ← N rows · Xms
[ ] Navigating to Overview (after a filter change) logs three calls
    (get_sales_summary / sales_by_month / sales_by_region).
[ ] Switching between Orders (tall) and Products (short) logs:
    ⤢ size-changed 1200×NNN → 1200×MMM  (numbers actually change).
[ ] Newest line is on top; the log caps (doesn't grow unbounded).
```

- [ ] **Step 5: Commit**

```bash
git add src/sales_dashboard/ui/app.js
git commit -m "feat(ui): toggleable dev readout (pill + D) for tool calls + resize"
```

---

### Task 7: Guard each view's backing-tool data contract

**Files:**
- Test: `tests/integration/test_tools.py` (append)

These lock the keys each view reads from its tool, so a future query change can't silently break a view. They should pass immediately (the tools already exist) — they are **contract guards**, not red→green.

- [ ] **Step 1: Add the contract test**

Append to `tests/integration/test_tools.py`:

```python
async def test_view_backing_tools_expose_required_keys(client):
    # Each tab renders from its own granular tool. Guard the exact keys the UI reads
    # so a query refactor can't silently break a view. (list tools → {"result": [...]})
    products = (await client.call_tool("top_products", {})).structured_content["result"]
    assert products and {"product", "category", "revenue", "units"} <= set(products[0])

    reps = (await client.call_tool("sales_by_rep", {})).structured_content["result"]
    assert reps and {"rep", "region", "revenue", "orders"} <= set(reps[0])

    months = (await client.call_tool("sales_by_month", {})).structured_content["result"]
    assert months and {"month", "revenue"} <= set(months[0])

    regions = (await client.call_tool("sales_by_region", {})).structured_content["result"]
    assert regions and {"region", "revenue"} <= set(regions[0])

    orders = (await client.call_tool("list_orders", {})).structured_content["result"]
    assert orders and {"date", "customer", "region", "rep", "units", "total"} <= set(orders[0])

    summary = (await client.call_tool("get_sales_summary", {})).structured_content
    assert {"revenue", "orders", "aov", "units", "deltas"} <= set(summary)
```

- [ ] **Step 2: Run it to verify it passes**

Run: `uv run pytest tests/integration/test_tools.py::test_view_backing_tools_expose_required_keys -q`
Expected: PASS (tools already return these keys; this guards them going forward).

- [ ] **Step 3: Commit**

```bash
git add tests/integration/test_tools.py
git commit -m "test: guard per-view backing-tool data contracts"
```

---

### Task 8: Full regression + coverage gate + live smoke

**Files:** none (verification only)

- [ ] **Step 1: Run the whole suite**

Run: `uv run pytest -q`
Expected: PASS (all unit + integration).

- [ ] **Step 2: Enforce the coverage gate (explicit, as the repo intends)**

Run: `uv run pytest --cov=sales_dashboard --cov-report=term-missing --cov-fail-under=90 -q`
Expected: PASS, total coverage ≥ 90%. (No Python logic changed, so coverage should be unaffected.)

- [ ] **Step 3: Final live smoke in Claude**

`uv run mcp-apps serve` → reconnect the connector → open the dashboard → run the full checklists from Task 5 Step 3 and Task 6 Step 4 once more, end to end, in one sitting.

- [ ] **Step 4: Confirm the branch is clean and ready**

```bash
git status
git log --oneline main..HEAD
```
Expected: working tree clean; commits for tests, HTML, CSS, bridge, app core, readout, contract guards.

---

## Self-Review

- **Spec coverage:** four views ✓ (Task 2/5), per-view lazy fetch + cache ✓ (Task 5), Overview instant `__INITIAL__` paint ✓ (Task 5 boot), hash routing ✓ (Task 5), resize already-plumbed + made visible ✓ (Task 4 emit + Task 5/6 verify), dev readout pill + D ✓ (Task 2/3/4/6), no server change ✓, Python suite green + coverage gate ✓ (Task 8), live-only UI validation ✓ (Task 5/6/8 checklists), error handling (failed fetch not cached) ✓ (Task 5 `ensureView`).
- **Placeholder scan:** none — every code/test/command step is concrete.
- **Type/name consistency:** `asRows` (not `rows`) avoids shadowing the `rankedList(container, rows, opts)` parameter; `MCPApp.onActivity` defined in Task 4 and consumed in Task 6; `ev.kind` values (`call-start`/`call-end`/`call-error`/`size`) emitted in Task 4 match those handled in Task 6; `cache[view] = {sig, data}` shape consistent across `ensureView`/seed/`onToolResult`; `#dev-pill`/`#dev-readout`/`#ro-log` consistent across HTML (Task 2), CSS (Task 3), JS (Task 6).
