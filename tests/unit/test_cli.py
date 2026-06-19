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


def test_serve_aborts_without_cloudflared():
    calls = {"spawn": 0, "run": 0}

    def boom():
        raise SystemExit(2)

    def _fake_spawn(*a, **k):
        calls["spawn"] += 1
        return FakeProc([])

    def _fake_run(*a, **k):
        calls["run"] += 1

    with pytest.raises(SystemExit):
        cli.serve(require=boom, spawn_tunnel=_fake_spawn, run_server=_fake_run)
    assert calls == {"spawn": 0, "run": 0}


def test_serve_quick_tunnel_runs_then_tears_down():
    proc = FakeProc(["INF | https://x-y-1.trycloudflare.com |\n"])
    rec = {}
    cli.serve(
        host="0.0.0.0", port=8000, path="/mcp",
        require=lambda: "cloudflared",
        spawn_tunnel=lambda *a, **k: proc,
        run_server=lambda h, p, pa, st: rec.update(args=(h, p, pa, st)),
        wait_for_port=lambda *a, **k: True,
        out=lambda *_: None,
    )
    assert rec["args"] == ("0.0.0.0", 8000, "/mcp", False)
    assert proc.terminated is True


def test_serve_named_prints_stable_banner():
    out = []
    cli.serve(
        named="mcp-demo.example.com", path="/mcp",
        require=lambda: "cloudflared",
        spawn_tunnel=lambda *a, **k: FakeProc([]),
        run_server=lambda *a, **k: None,
        wait_for_port=lambda *a, **k: True,
        out=out.append,
    )
    assert any("https://mcp-demo.example.com/mcp" in str(o) for o in out)


def test_serve_tears_down_on_keyboard_interrupt():
    proc = FakeProc(["INF | https://a-b-2.trycloudflare.com |\n"])

    def interrupt(*a, **k):
        raise KeyboardInterrupt

    cli.serve(
        require=lambda: "cloudflared",
        spawn_tunnel=lambda *a, **k: proc,
        run_server=interrupt,
        wait_for_port=lambda *a, **k: True,
        out=lambda *_: None,
    )
    assert proc.terminated is True


def test_main_seed_invokes_seed(monkeypatch):
    called = {"seed": 0}
    monkeypatch.setattr("sales_dashboard.seed.main", lambda: called.__setitem__("seed", 1))
    assert cli.main(["seed"]) == 0
    assert called["seed"] == 1


def test_main_serve_passes_flags(monkeypatch):
    captured = {}
    monkeypatch.setattr(cli, "serve", lambda **kw: captured.update(kw))
    cli.main(["serve", "--named", "h.example.com", "--port", "9001"])
    assert captured["named"] == "h.example.com"
    assert captured["port"] == 9001
