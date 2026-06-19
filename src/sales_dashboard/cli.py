"""`mcp-apps` command line: seed the database, or serve it over a Cloudflare tunnel.

`serve` ALWAYS opens a tunnel — the server is meant to be reachable by Claude over
HTTPS, not purely local. It fails fast if `cloudflared` is not installed.
"""

from __future__ import annotations

import argparse
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable

from . import config as C

_TRYCF = re.compile(r"https://[a-z0-9][a-z0-9.-]*\.trycloudflare\.com")


def parse_tunnel_url(line: str) -> str | None:
    """Extract a `*.trycloudflare.com` URL from a cloudflared log line, if present."""
    m = _TRYCF.search(line)
    return m.group(0) if m else None


def build_connector_url(public_url: str, path: str) -> str:
    """Join a public base URL and the MCP path with exactly one slash."""
    if not path.startswith("/"):
        path = "/" + path
    return public_url.rstrip("/") + path


def format_banner(connector_url: str) -> str:
    """The boxed 'paste this into Claude' banner."""
    bar = "=" * 66
    return (
        f"\n{bar}\n"
        f"  CONNECTOR URL — paste into Claude → Add custom connector:\n"
        f"      {connector_url}\n"
        f"{bar}\n"
    )


def wait_for_port(host: str, port: int, timeout: float = 10.0,
                  interval: float = 0.1) -> bool:
    """Poll a TCP port until it accepts a connection or ``timeout`` elapses."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(interval)
            if s.connect_ex((host, port)) == 0:
                return True
        time.sleep(interval)
    return False


def require_cloudflared(which: Callable[[str], str | None] = shutil.which) -> str:
    """Return the cloudflared path, or print an install hint and exit non-zero."""
    path = which("cloudflared")
    if path is None:
        sys.stderr.write(
            "error: 'cloudflared' was not found on PATH.\n"
            "The dashboard is served over a Cloudflare tunnel, so cloudflared is required.\n"
            "Install it: "
            "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/\n"
            "  macOS:  brew install cloudflared\n"
        )
        raise SystemExit(2)
    return path


def announce_tunnel(proc: subprocess.Popen[str], path: str, *,
                    out: Callable[[str], None] = print,
                    parse: Callable[[str], str | None] = parse_tunnel_url) -> str | None:
    """Stream cloudflared output, print the connector banner on the first URL, drain to EOF."""
    connector: str | None = None
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip("\n")
        out(line)
        if connector is None:
            url = parse(line)
            if url:
                connector = build_connector_url(url, path)
                out(format_banner(connector))
    if connector is None:
        out("warning: tunnel URL not detected from cloudflared output")
    return connector
