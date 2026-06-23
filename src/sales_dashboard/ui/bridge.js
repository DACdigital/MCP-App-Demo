/* ─────────────────────────────────────────────────────────────────────────
 * MCP Apps bridge — SEP-1865 (spec 2026-01-26).
 *
 * The host renders this HTML in a sandboxed iframe and speaks JSON-RPC 2.0 over
 * window.postMessage. This module is deliberately ISOLATED so it can be swapped
 * if a given host (e.g. Claude Cowork) turns out to speak a different shape.
 *
 *   View → Host (requests):  ui/initialize, then tools/call
 *   Host → View (notifs):    ui/notifications/tool-input   (initial tool args)
 *                            ui/notifications/tool-result  (CallToolResult)
 *                            ui/notifications/size-changed
 *
 * Every inbound message is logged to the console so you can confirm the real
 * shapes via the MCP Inspector / Cowork devtools during the validation gate.
 * ───────────────────────────────────────────────────────────────────────── */
window.MCPApp = (function () {
  "use strict";

  const PROTOCOL_VERSION = "2026-01-26";
  let nextId = 1;
  const pending = new Map();
  const handlers = { toolResult: null, toolInput: null, sizeChanged: null, teardown: null };
  let ready = false;
  let activity = null; // optional observer (the dev readout) for calls + size events
  function emit(ev) { if (activity) { try { activity(ev); } catch (_) { /* never break the bridge */ } } }
  function now() { return (window.performance && performance.now) ? performance.now() : 0; }

  function post(msg) {
    console.log("[mcp-app] ⇒ host:", msg);
    try { window.parent.postMessage(msg, "*"); }
    catch (e) { console.error("[mcp-app] postMessage failed", e); }
  }

  function rpc(method, params, timeoutMs) {
    return new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      post({ jsonrpc: "2.0", id, method, params: params || {} });
      const ms = timeoutMs || 20000;
      setTimeout(() => {
        if (pending.has(id)) { pending.delete(id); reject(new Error("RPC timeout: " + method)); }
      }, ms);
    });
  }

  window.addEventListener("message", (ev) => {
    const msg = ev.data;
    if (!msg || typeof msg !== "object") return;
    console.log("[mcp-app] ⇐ host:", msg);

    // JSON-RPC response to one of our requests
    if (msg.id !== undefined && ("result" in msg || "error" in msg)) {
      const p = pending.get(msg.id);
      if (p) {
        pending.delete(msg.id);
        if (msg.error) reject(p, msg.error); else p.resolve(msg.result);
      }
      return;
    }

    // JSON-RPC REQUEST from host (has both id AND method) → we MUST answer with
    // a result, or the host's response decoder validates `undefined` and the app
    // is torn down. Known view-directed requests: ui/resource-teardown, ping.
    if (msg.id !== undefined && msg.method) {
      if (msg.method === "ui/resource-teardown" && handlers.teardown) {
        try { handlers.teardown(msg.params); } catch (_) { /* ignore */ }
      }
      post({ jsonrpc: "2.0", id: msg.id, result: {} });
      return;
    }

    // Host → view notifications (no id)
    switch (msg.method) {
      case "ui/notifications/tool-input":
        handlers.toolInput && handlers.toolInput(msg.params); break;
      case "ui/notifications/tool-result":
        handlers.toolResult && handlers.toolResult(msg.params); break;
      case "ui/notifications/size-changed":
        handlers.sizeChanged && handlers.sizeChanged(msg.params); break;
    }
  });

  function reject(p, error) {
    p.reject(new Error(error && error.message ? error.message : JSON.stringify(error)));
  }

  // Unwrap a CallToolResult into plain data (structuredContent preferred).
  function unwrap(result) {
    if (!result) return null;
    if (result.structuredContent !== undefined) return result.structuredContent;
    if (Array.isArray(result.content)) {
      const t = result.content.find((c) => c && c.type === "text");
      if (t) { try { return JSON.parse(t.text); } catch (_) { return t.text; } }
    }
    return result;
  }

  // Report our content size to the host. The view is a cross-origin iframe, so
  // the host can't measure us — it sizes the iframe (and drops its loading
  // spinner) from these notifications. Mirrors the official SDK's autoResize.
  function sendSizeChanged(width, height) {
    post({ jsonrpc: "2.0", method: "ui/notifications/size-changed",
           params: { width, height } });
  }

  function setupSizeReporting() {
    let scheduled = false, lastW = 0, lastH = 0;
    function measure() {
      if (scheduled) return;
      scheduled = true;
      requestAnimationFrame(() => {
        scheduled = false;
        const html = document.documentElement;
        const prev = html.style.height;
        html.style.height = "max-content";
        const height = Math.ceil(html.getBoundingClientRect().height);
        html.style.height = prev;
        const width = Math.ceil(window.innerWidth);
        if (width !== lastW || height !== lastH) {
          emit({ kind: "size", from: lastW + "×" + lastH, to: width + "×" + height });
          lastW = width; lastH = height;
          sendSizeChanged(width, height);
        }
      });
    }
    measure(); // fire one immediately so the host can size + reveal the app
    try {
      const ro = new ResizeObserver(measure);
      // html/body are pinned to height:100% (the iframe's own height), so they
      // only resize when the HOST resizes us — never when our content changes.
      // Also observe the in-flow content root, whose height DOES track content,
      // so tab switches / lazy data loads re-measure and the iframe reflows.
      const root = document.getElementById("app") || document.body.firstElementChild;
      if (root) ro.observe(root);
      ro.observe(document.documentElement);
      ro.observe(document.body);
    } catch (_) { /* ResizeObserver unavailable — the initial measure still ran */ }
    window.addEventListener("resize", measure);
  }

  async function init() {
    try {
      await rpc("ui/initialize", {
        protocolVersion: PROTOCOL_VERSION,
        capabilities: {},
        // The host's schema validates `appInfo` (the SDK's field name), NOT the
        // spec-prose `clientInfo`. Send appInfo; include clientInfo too for hosts
        // that want it (non-strict Zod objects ignore the extra key).
        appInfo: { name: "sales-dashboard", version: "1.0.0" },
        clientInfo: { name: "sales-dashboard", version: "1.0.0" },
        appCapabilities: { availableDisplayModes: ["inline", "fullscreen"] },
      }, 8000);
      // REQUIRED by the spec: signal the view is ready once the handshake lands.
      post({ jsonrpc: "2.0", method: "ui/notifications/initialized" });
    } catch (e) {
      // Non-fatal: some hosts don't answer the handshake. Send initialized anyway
      // so a host that skips the response still marks the app ready.
      console.warn("[mcp-app] ui/initialize did not complete:", e.message);
      post({ jsonrpc: "2.0", method: "ui/notifications/initialized" });
    }
    setupSizeReporting(); // tell the host our height so it sizes + reveals us
    ready = true;
  }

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

  return {
    init,
    callTool,
    unwrap,
    onToolResult: (fn) => { handlers.toolResult = fn; },
    onToolInput: (fn) => { handlers.toolInput = fn; },
    onSizeChanged: (fn) => { handlers.sizeChanged = fn; },
    onActivity: (fn) => { activity = fn; },
    onTeardown: (fn) => { handlers.teardown = fn; },
    isReady: () => ready,
  };
})();
