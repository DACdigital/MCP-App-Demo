"""Entrypoint: `uv run server.py` → starts the MCP server (streamable HTTP).

Serves http://<host>:<port><path> (default http://0.0.0.0:8000/mcp).
Override with MCP_HOST / MCP_PORT / MCP_PATH env vars.
"""

from sales_dashboard.server import run

if __name__ == "__main__":
    run()
