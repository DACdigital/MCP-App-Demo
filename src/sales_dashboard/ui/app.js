/* Dashboard wiring: filters → live tool calls → re-render. */
(function () {
  "use strict";

  const CFG = window.__CONFIG__ || {};
  const $ = (sel) => document.querySelector(sel);

  // ── state ──────────────────────────────────────────────────────────────────
  const state = {
    date_from: CFG.defaultFrom,
    date_to: CFG.defaultTo,
    region: null,
    product: null,        // product filter applies to the orders table only
    sortKey: "date",
    sortDir: "desc",
    search: "",
  };
  let lastData = window.__INITIAL__ || null;
  let ordersCache = [];   // current order rows (client-side sort/search)

  // ── formatting ─────────────────────────────────────────────────────────────
  const fullMoney = new Intl.NumberFormat(undefined, {
    style: "currency", currency: CFG.currencyCode || "USD", maximumFractionDigits: 0,
  });
  const fmtInt = new Intl.NumberFormat();
  const money = (n) => (window.Charts ? window.Charts.money(n) : "$" + n);
  const fullMoneyStr = (n) => fullMoney.format(n || 0);

  // ── filter chips ───────────────────────────────────────────────────────────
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

  function esc(s) {
    return String(s).replace(/[&<>"]/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  // ── full render from a dashboard payload ────────────────────────────────────
  function render(data) {
    if (!data) return;
    lastData = data;
    if (data.filters) {
      state.date_from = data.filters.date_from;
      state.date_to = data.filters.date_to;
      if (data.filters.region !== undefined) state.region = data.filters.region;
    }
    $("#period-label").textContent = `${state.date_from} → ${state.date_to}` +
      (state.region ? ` · ${state.region}` : " · all regions");
    syncControls();
    renderChips();
    renderKpis(data.summary);
    window.Charts.line($("#chart-month"), data.by_month);
    window.Charts.bars($("#chart-region"), data.by_region, {
      selected: state.region,
      onSelect: (region) => setRegion(state.region === region ? null : region),
    });
    rankedList($("#top-products"), data.top_products, {
      name: (r) => r.product, sub: (r) => `${r.category} · ${fmtInt.format(r.units)} units`,
      onClick: (r) => setProduct(state.product === r.product ? null : r.product),
      selected: (r) => r.product === state.product,
    });
    rankedList($("#rep-board"), data.by_rep, {
      name: (r) => r.rep, sub: (r) => `${r.region} · ${fmtInt.format(r.orders)} orders`,
    });
    ordersCache = data.orders || [];
    renderOrders();
  }

  // ── live data fetches via the bridge ────────────────────────────────────────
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

  async function refresh() {
    setLoading(true);
    try {
      const data = await MCPApp.callTool("get_dashboard_data", {
        date_from: state.date_from, date_to: state.date_to, region: state.region,
      });
      // product filter only affects the orders table → separate live call
      render(data);
      if (state.product) await refreshOrders();
    } catch (e) {
      console.error(e);
      showError("Could not load data: " + e.message);
    } finally {
      setLoading(false);
    }
  }

  async function refreshOrders() {
    setLoading(true);
    try {
      ordersCache = await MCPApp.callTool("list_orders", {
        date_from: state.date_from, date_to: state.date_to,
        region: state.region, product: state.product, limit: 100, sort: "date_desc",
      }) || [];
      renderOrders();
      renderChips();
    } catch (e) {
      showError("Could not filter orders: " + e.message);
    } finally {
      setLoading(false);
    }
  }

  // ── filter setters ───────────────────────────────────────────────────────
  function setRegion(region) { state.region = region; clearPreset(); refresh(); }
  function setProduct(product) {
    state.product = product;
    renderChips();
    refreshOrders();
  }
  function setRange(from, to) { state.date_from = from; state.date_to = to; refresh(); }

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
    // Instant first paint from embedded data (zero round-trip).
    if (window.__INITIAL__) render(window.__INITIAL__);

    // If the host pushes an open_sales_dashboard result with specific filters,
    // adopt it (handles the model opening the app pre-filtered).
    MCPApp.onToolResult((params) => {
      const payload = MCPApp.unwrap(params);
      const data = payload && payload.data ? payload.data : payload;
      if (data && data.summary) render(data);
    });
    MCPApp.onSizeChanged((p) => console.debug("[mcp-app] size:", p));
    MCPApp.init();
  }

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
