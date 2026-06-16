#!/usr/bin/env bash
# Start the MCP server with streamable-HTTP transport.
# Binds 0.0.0.0:8000/mcp by default. Override with env vars.
set -euo pipefail

export MCP_HOST="${MCP_HOST:-0.0.0.0}"
export MCP_PORT="${MCP_PORT:-8000}"
export MCP_PATH="${MCP_PATH:-/mcp}"

cd "$(dirname "$0")/.."

echo "Starting MCP server on http://${MCP_HOST}:${MCP_PORT}${MCP_PATH}"
echo "(local connector URL: http://localhost:${MCP_PORT}${MCP_PATH})"
exec uv run server.py
