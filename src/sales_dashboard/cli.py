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


def _spawn_cloudflared(port: int, *, named: str | None,
                       tunnel_name: str) -> subprocess.Popen[str]:  # pragma: no cover
    """Launch cloudflared; quick tunnel by default, named tunnel when `named` is set."""
    target = f"http://localhost:{port}"
    if named:
        argv = ["cloudflared", "tunnel", "run", "--url", target, tunnel_name]
    else:
        argv = ["cloudflared", "tunnel", "--url", target]
    return subprocess.Popen(
        argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, start_new_session=True,
    )


def _run_server(host: str, port: int, path: str, stateless: bool) -> None:  # pragma: no cover
    from .server import run as run_server
    run_server(host=host, port=port, path=path, stateless=stateless)


def _terminate(proc: subprocess.Popen[str] | None, grace: float = 5.0) -> None:
    """Stop cloudflared. start_new_session isolates it from terminal Ctrl-C, so we
    must terminate it explicitly here."""
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=grace)
    except Exception:  # pragma: no cover - timeout path
        proc.kill()


def serve(*, named: str | None = None, tunnel_name: str = "mcp-demo",
          host: str | None = None, port: int | None = None, path: str | None = None,
          stateless: bool = False,
          require: Callable[[], str] = require_cloudflared,
          spawn_tunnel: Callable[..., subprocess.Popen[str]] = _spawn_cloudflared,
          run_server: Callable[[str, int, str, bool], None] = _run_server,
          wait_for_port: Callable[..., bool] = wait_for_port,
          out: Callable[[str], None] = print) -> None:
    """Run the server AND a Cloudflare tunnel; tear both down on exit."""
    host = host or C.SERVER_HOST
    port = port if port is not None else C.SERVER_PORT
    path = path or C.SERVER_PATH

    require()  # fail fast if cloudflared is missing (server never starts)

    holder: dict[str, subprocess.Popen[str] | None] = {"proc": None}

    def tunnel_worker() -> None:
        # Wait for the server (main thread) to bind before cloudflared dials it,
        # so the tunnel log isn't full of connection-refused retries.
        wait_for_port("127.0.0.1", port)
        proc = spawn_tunnel(port, named=named, tunnel_name=tunnel_name)
        holder["proc"] = proc
        if named:
            out(format_banner(build_connector_url(f"https://{named}", path)))
            assert proc.stdout is not None
            for raw in proc.stdout:  # just echo/drain; URL is already known
                out(raw.rstrip("\n"))
        else:
            out(f"Opening Cloudflare quick tunnel to http://localhost:{port} …")
            announce_tunnel(proc, path, out=out)

    worker = threading.Thread(target=tunnel_worker, daemon=True)
    worker.start()
    try:
        run_server(host, port, path, stateless)
    except KeyboardInterrupt:
        out("\nShutting down …")
    finally:
        worker.join(timeout=5)
        _terminate(holder["proc"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mcp-apps",
        description="Seed the sales DB, or serve the dashboard over a Cloudflare tunnel.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed", help="Build the deterministic SQLite database")

    p = sub.add_parser("serve", help="Serve over a Cloudflare tunnel (cloudflared required)")
    p.add_argument("--named", metavar="HOST", default=None,
                   help="Use a stable named tunnel mapped to this hostname")
    p.add_argument("--tunnel-name", default="mcp-demo",
                   help="cloudflared named-tunnel name (with --named)")
    p.add_argument("--host", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--path", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "seed":
        from .seed import main as seed_main
        seed_main()
        return 0
    if args.cmd == "serve":
        serve(named=args.named, tunnel_name=args.tunnel_name,
              host=args.host, port=args.port, path=args.path)
        return 0
    return 1  # pragma: no cover - argparse enforces a subcommand


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
