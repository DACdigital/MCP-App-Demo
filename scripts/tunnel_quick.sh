#!/usr/bin/env bash
# Option A — zero-config ephemeral Cloudflare quick tunnel.
# Exposes the local server over public HTTPS and prints the exact connector URL.
# The server must already be running (scripts/run_server.sh) on $MCP_PORT.
set -euo pipefail

PORT="${MCP_PORT:-8000}"
ENDPOINT="${MCP_PATH:-/mcp}"

command -v cloudflared >/dev/null 2>&1 || {
  echo "cloudflared not found. Install it: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/" >&2
  exit 1
}

echo "Opening Cloudflare quick tunnel to http://localhost:${PORT} ..."
echo "(leave this running; Ctrl-C to stop)"
echo

# Stream cloudflared output and surface the public URL + the connector URL to paste.
cloudflared tunnel --url "http://localhost:${PORT}" 2>&1 | while IFS= read -r line; do
  echo "$line"
  if [[ "$line" =~ (https://[a-zA-Z0-9._-]+\.trycloudflare\.com) ]]; then
    url="${BASH_REMATCH[1]}"
    echo
    echo "=================================================================="
    echo "  CONNECTOR URL — paste this into Claude → Add custom connector:"
    echo "      ${url}${ENDPOINT}"
    echo "=================================================================="
    echo
  fi
done
