# tests/integration/test_app_resource.py
from fastmcp.apps import UI_MIME_TYPE

from sales_dashboard.server import DASHBOARD_URI


def _meta_of(obj):
    return getattr(obj, "meta", None) or getattr(obj, "_meta", None) or {}


async def test_ui_resource_registered_with_app_mimetype(client):
    resources = {str(r.uri): r for r in await client.list_resources()}
    assert DASHBOARD_URI in resources
    assert resources[DASHBOARD_URI].mimeType == UI_MIME_TYPE


async def test_open_tool_links_the_ui_resource(client):
    tools = {t.name: t for t in await client.list_tools()}
    ui_meta = (_meta_of(tools["open_sales_dashboard"]) or {}).get("ui", {})
    assert ui_meta.get("resourceUri") == DASHBOARD_URI


async def test_resource_html_is_fully_assembled(client):
    read = await client.read_resource(DASHBOARD_URI)
    html = read[0].text
    assert "/*__" not in html
    assert "window.__INITIAL__ =" in html


async def test_resource_declares_google_fonts_csp(client):
    # Poppins loads from Google Fonts; the resource must declare those origins so
    # a host that honors the CSP doesn't block the font request.
    resources = {str(r.uri): r for r in await client.list_resources()}
    csp = _meta_of(resources[DASHBOARD_URI]).get("ui", {}).get("csp", {})
    domains = csp.get("resourceDomains", [])
    assert "https://fonts.googleapis.com" in domains
    assert "https://fonts.gstatic.com" in domains
