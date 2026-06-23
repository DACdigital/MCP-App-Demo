# tests/unit/test_ui_assembly.py
import shutil

from sales_dashboard import config as C
from sales_dashboard import server


def test_build_html_substitutes_all_markers():
    html = server.build_dashboard_html()
    assert "/*__" not in html          # no leftover template markers
    assert "window.__CONFIG__ =" in html
    assert "window.__INITIAL__ =" in html
    assert "<title>Sales Dashboard</title>" in html


def test_ui_version_is_stable_and_busts_on_change(monkeypatch, tmp_path):
    # Copy the real UI assets into a temp dir and point _ui_version at it.
    dst = tmp_path / "ui"
    shutil.copytree(C.UI_DIR, dst)
    monkeypatch.setattr(server.C, "UI_DIR", dst)

    v1 = server._ui_version()
    assert server._ui_version() == v1          # stable for identical bytes

    (dst / "app.js").write_text((dst / "app.js").read_text() + "\n// tweak\n")
    assert server._ui_version() != v1          # busts when an asset changes


def test_dashboard_renders_four_view_tabs():
    html = server.build_dashboard_html()
    for view in ("overview", "products", "reps", "orders"):
        assert f'data-view="{view}"' in html, f"missing tab for {view}"
        assert f'id="view-{view}"' in html, f"missing container for {view}"


def test_dashboard_includes_dev_readout():
    html = server.build_dashboard_html()
    assert 'id="dev-readout"' in html
    assert 'id="dev-pill"' in html


def test_bridge_exposes_onActivity_hook():
    html = server.build_dashboard_html()
    assert "onActivity" in html  # readout subscribes to tool-call + size events


def test_resize_observer_tracks_content_container():
    # html/body are pinned to height:100% (the iframe's height), so they never
    # resize when our *content* does — only when the host resizes the iframe.
    # The bridge must also observe the in-flow content root (#app), whose height
    # tracks content, or tab switches / data loads won't re-fire size-changed.
    html = server.build_dashboard_html()
    assert "ResizeObserver" in html
    assert 'getElementById("app")' in html
