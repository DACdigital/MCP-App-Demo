/* Inline-SVG charts — zero external deps, guaranteed to render in the sandbox. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const theme = (window.__CONFIG__ && window.__CONFIG__.theme) || {};
  const GRAD_FROM = theme.grad_from || "#ff5508";
  const GRAD_TO = theme.grad_to || "#ff27b8";

  function svg(tag, attrs, text) {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    if (text != null) el.textContent = text;
    return el;
  }

  // A <linearGradient> the brand uses across charts. `vertical` flips the axis.
  function gradient(id, vertical, stops) {
    const g = svg("linearGradient", vertical
      ? { id, x1: "0", y1: "0", x2: "0", y2: "1" }
      : { id, x1: "0", y1: "0", x2: "1", y2: "0" });
    stops.forEach((s) => g.appendChild(svg("stop", s)));
    return g;
  }

  // Compact money for axis/labels: $1.2M, $940K, $530.
  function money(n) {
    const sym = (window.__CONFIG__ && window.__CONFIG__.currency) || "$";
    const a = Math.abs(n);
    if (a >= 1e9) return sym + (n / 1e9).toFixed(1) + "B";
    if (a >= 1e6) return sym + (n / 1e6).toFixed(1) + "M";
    if (a >= 1e3) return sym + Math.round(n / 1e3) + "K";
    return sym + Math.round(n);
  }

  function niceMax(v) {
    if (v <= 0) return 1;
    const pow = Math.pow(10, Math.floor(Math.log10(v)));
    const f = v / pow;
    const step = f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10;
    return step * pow;
  }

  // ── Line chart: revenue by month ──────────────────────────────────────────
  function line(container, series) {
    container.innerHTML = "";
    const W = 640, H = 260, padL = 56, padR = 16, padT = 16, padB = 34;
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
    if (!series || !series.length) { container.appendChild(root); return; }

    // brand gradients: a left→right stroke and a soft vertical area fade
    const defs = svg("defs", {});
    defs.appendChild(gradient("dacLine", false, [
      { offset: "0", "stop-color": GRAD_FROM },
      { offset: "1", "stop-color": GRAD_TO },
    ]));
    defs.appendChild(gradient("dacArea", true, [
      { offset: "0", "stop-color": GRAD_TO, "stop-opacity": "0.20" },
      { offset: "1", "stop-color": GRAD_TO, "stop-opacity": "0" },
    ]));
    root.appendChild(defs);

    const innerW = W - padL - padR, innerH = H - padT - padB;
    const maxV = niceMax(Math.max(...series.map((d) => d.revenue)));
    const x = (i) => padL + (series.length === 1 ? innerW / 2 : (i / (series.length - 1)) * innerW);
    const y = (v) => padT + innerH - (v / maxV) * innerH;

    // gridlines + y labels
    const ticks = 4;
    for (let t = 0; t <= ticks; t++) {
      const val = (maxV / ticks) * t;
      const gy = y(val);
      root.appendChild(svg("line", { x1: padL, y1: gy, x2: W - padR, y2: gy, stroke: theme.grid, "stroke-width": 1 }));
      root.appendChild(svg("text", { x: padL - 8, y: gy + 3.5, "text-anchor": "end", "font-size": 10, fill: theme.muted }, money(val)));
    }

    // x labels (~6 evenly spaced)
    const step = Math.max(1, Math.round(series.length / 6));
    series.forEach((d, i) => {
      if (i % step === 0 || i === series.length - 1) {
        root.appendChild(svg("text", { x: x(i), y: H - 12, "text-anchor": "middle", "font-size": 10, fill: theme.muted }, d.month.slice(2)));
      }
    });

    // area + line (brand gradient)
    const linePts = series.map((d, i) => `${x(i)},${y(d.revenue)}`).join(" ");
    const areaPts = `${padL},${y(0)} ${linePts} ${x(series.length - 1)},${y(0)}`;
    root.appendChild(svg("polygon", { points: areaPts, fill: "url(#dacArea)", stroke: "none" }));
    root.appendChild(svg("polyline", { points: linePts, fill: "none", stroke: "url(#dacLine)", "stroke-width": 3, "stroke-linejoin": "round", "stroke-linecap": "round" }));

    // dots w/ native tooltip
    series.forEach((d, i) => {
      const dot = svg("circle", { cx: x(i), cy: y(d.revenue), r: 3, fill: theme.surface, stroke: theme.accent, "stroke-width": 2 });
      dot.appendChild(svg("title", {}, `${d.month}: ${money(d.revenue)} · ${d.orders} orders`));
      root.appendChild(dot);
    });

    container.appendChild(root);
  }

  // ── Bar chart: revenue by region (clickable) ────────────────────────────────
  function bars(container, data, opts) {
    opts = opts || {};
    container.innerHTML = "";
    const W = 420, H = 260, padL = 56, padR = 12, padT = 16, padB = 34;
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" });
    if (!data || !data.length) { container.appendChild(root); return; }

    // brand gradient for the bars (top→bottom orange→magenta)
    const defs = svg("defs", {});
    defs.appendChild(gradient("dacBar", true, [
      { offset: "0", "stop-color": GRAD_FROM },
      { offset: "1", "stop-color": GRAD_TO },
    ]));
    root.appendChild(defs);

    const innerW = W - padL - padR, innerH = H - padT - padB;
    const maxV = niceMax(Math.max(...data.map((d) => d.revenue)));
    const y = (v) => padT + innerH - (v / maxV) * innerH;
    const slot = innerW / data.length;
    const bw = Math.min(64, slot * 0.55);

    const ticks = 4;
    for (let t = 0; t <= ticks; t++) {
      const val = (maxV / ticks) * t, gy = y(val);
      root.appendChild(svg("line", { x1: padL, y1: gy, x2: W - padR, y2: gy, stroke: theme.grid, "stroke-width": 1 }));
      root.appendChild(svg("text", { x: padL - 8, y: gy + 3.5, "text-anchor": "end", "font-size": 10, fill: theme.muted }, money(val)));
    }

    data.forEach((d, i) => {
      const cx = padL + slot * i + slot / 2;
      const bh = (d.revenue / maxV) * innerH;
      const selected = opts.selected === d.region;
      const dimmed = opts.selected && !selected;
      const g = svg("g", { style: "cursor:pointer" });
      const rect = svg("rect", {
        x: cx - bw / 2, y: y(d.revenue), width: bw, height: Math.max(0, bh),
        rx: 7, fill: "url(#dacBar)", opacity: dimmed ? 0.32 : 1,
      });
      rect.appendChild(svg("title", {}, `${d.region}: ${money(d.revenue)} · ${d.orders} orders`));
      g.appendChild(rect);
      g.appendChild(svg("text", { x: cx, y: y(d.revenue) - 6, "text-anchor": "middle", "font-size": 11, "font-weight": 650, fill: theme.text }, money(d.revenue)));
      g.appendChild(svg("text", { x: cx, y: H - 12, "text-anchor": "middle", "font-size": 11, "font-weight": selected ? 700 : 500, fill: selected ? theme.accent : theme.muted }, d.region));
      if (opts.onSelect) g.addEventListener("click", () => opts.onSelect(d.region));
      root.appendChild(g);
    });

    container.appendChild(root);
  }

  window.Charts = { line, bars, money };
})();
