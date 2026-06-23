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
    setupReadout();
    MCPApp.init();
  }

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
