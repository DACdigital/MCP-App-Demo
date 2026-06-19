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


class FakeProc:
    """Stand-in for subprocess.Popen with a finite, iterable stdout."""

    def __init__(self, lines):
        self.stdout = iter(lines)
        self.pid = 999_999_999
        self.terminated = False
        self.killed = False
        self._alive = True

    def terminate(self):
        self.terminated = True
        self._alive = False

    def kill(self):
        self.killed = True
        self._alive = False

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return None if self._alive else 0


def test_require_cloudflared_returns_path_when_present():
    assert cli.require_cloudflared(which=lambda _: "/usr/bin/cloudflared") == "/usr/bin/cloudflared"


def test_require_cloudflared_exits_when_absent(capsys):
    with pytest.raises(SystemExit) as e:
        cli.require_cloudflared(which=lambda _: None)
    assert e.value.code == 2
    assert "cloudflared" in capsys.readouterr().err


def test_announce_tunnel_prints_banner_and_returns_url():
    lines = ["booting\n", "INF | https://red-fox-9.trycloudflare.com |\n", "ready\n"]
    out = []
    url = cli.announce_tunnel(FakeProc(lines), "/mcp", out=out.append)
    assert url == "https://red-fox-9.trycloudflare.com/mcp"
    assert any("CONNECTOR URL" in line for line in out)


def test_announce_tunnel_warns_when_no_url():
    out = []
    url = cli.announce_tunnel(FakeProc(["nothing\n", "useful\n"]), "/mcp", out=out.append)
    assert url is None
    assert any("not detected" in line for line in out)
