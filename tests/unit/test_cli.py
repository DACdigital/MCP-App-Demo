# tests/unit/test_cli.py
import socket

import pytest

from sales_dashboard import cli


@pytest.mark.parametrize("line,expected", [
    ("2024 INF |  https://blue-cat-12.trycloudflare.com  |", "https://blue-cat-12.trycloudflare.com"),
    ("no url here", None),
    ("https://a.trycloudflare.com and https://b.trycloudflare.com", "https://a.trycloudflare.com"),
])
def test_parse_tunnel_url(line, expected):
    assert cli.parse_tunnel_url(line) == expected


@pytest.mark.parametrize("public,path,expected", [
    ("https://x.trycloudflare.com", "/mcp", "https://x.trycloudflare.com/mcp"),
    ("https://x.trycloudflare.com/", "/mcp", "https://x.trycloudflare.com/mcp"),
    ("https://x.trycloudflare.com", "mcp", "https://x.trycloudflare.com/mcp"),
])
def test_build_connector_url(public, path, expected):
    assert cli.build_connector_url(public, path) == expected


def test_format_banner_contains_url():
    banner = cli.format_banner("https://x.trycloudflare.com/mcp")
    assert "https://x.trycloudflare.com/mcp" in banner
    assert "CONNECTOR URL" in banner


def test_wait_for_port_true_when_listening():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]
    try:
        assert cli.wait_for_port("127.0.0.1", port, timeout=1.0) is True
    finally:
        srv.close()


def test_wait_for_port_false_on_timeout():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listening on `port` now
    assert cli.wait_for_port("127.0.0.1", port, timeout=0.3) is False
