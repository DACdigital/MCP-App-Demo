#!/usr/bin/env bash
# Option B — stable named tunnel mapped to a subdomain you own (e.g. rdck.eu).
# Gives a permanent connector URL: https://${TUNNEL_HOSTNAME}/mcp
#
# ── ONE-TIME SETUP (run these once; needs a browser login) ───────────────────
#   cloudflared tunnel login
#   cloudflared tunnel create "${TUNNEL_NAME:-mcp-demo}"
#   cloudflared tunnel route dns "${TUNNEL_NAME:-mcp-demo}" "${TUNNEL_HOSTNAME:-mcp-demo.rdck.eu}"
# That creates the tunnel credentials and a CNAME in your Cloudflare DNS.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

TUNNEL_NAME="${TUNNEL_NAME:-mcp-demo}"
TUNNEL_HOSTNAME="${TUNNEL_HOSTNAME:-mcp-demo.rdck.eu}"
PORT="${MCP_PORT:-8000}"
ENDPOINT="${MCP_PATH:-/mcp}"

command -v cloudflared >/dev/null 2>&1 || {
  echo "cloudflared not found. Install it first." >&2
  exit 1
}

if ! cloudflared tunnel list 2>/dev/null | grep -q "\b${TUNNEL_NAME}\b"; then
  echo "Tunnel '${TUNNEL_NAME}' not found. Run the one-time setup at the top of this script first." >&2
  exit 1
fi

echo "Connector URL (stable):  https://${TUNNEL_HOSTNAME}${ENDPOINT}"
echo "Routing ${TUNNEL_HOSTNAME} → http://localhost:${PORT} via tunnel '${TUNNEL_NAME}'"
echo

# --url maps ingress inline (no config.yml needed) for a single service.
exec cloudflared tunnel run --url "http://localhost:${PORT}" "${TUNNEL_NAME}"
