# tests/integration/test_tools.py
import pytest

EXPECTED_TOOLS = {
    "get_sales_summary", "sales_by_month", "sales_by_region", "top_products",
    "sales_by_rep", "list_orders", "get_dashboard_data", "open_sales_dashboard",
}


async def test_lists_all_expected_tools(client):
    names = {t.name for t in await client.list_tools()}
    assert names >= EXPECTED_TOOLS


@pytest.mark.parametrize("tool", ["sales_by_month", "top_products", "sales_by_rep", "list_orders"])
async def test_list_returning_tool_wrappers_smoke(client, tool):
    # Exercise each list-returning tool's wrapper end-to-end (the one-connection
    # refactor path), not just its underlying query. fastmcp wraps a list result
    # as {"result": [...]}.
    rows = (await client.call_tool(tool, {})).structured_content["result"]
    assert isinstance(rows, list) and len(rows) > 0


async def test_get_dashboard_data_bundles_every_widget(client):
    dash = (await client.call_tool("get_dashboard_data", {})).structured_content
    for key in ("filters", "summary", "by_month", "by_region", "top_products", "by_rep", "orders"):
        assert key in dash, key


async def test_summary_returns_revenue_and_deltas(client):
    s = (await client.call_tool("get_sales_summary", {})).structured_content
    assert "revenue" in s and "deltas" in s
    assert s["revenue"] > 0


async def test_sales_by_region_returns_three_regions(client):
    # list-returning tools are wrapped by fastmcp as {"result": [...]}
    rows = (await client.call_tool("sales_by_region", {})).structured_content["result"]
    assert {r["region"] for r in rows} == {"EMEA", "NA", "APAC"}


async def test_region_filter_applies_and_narrows(client):
    all_ = (await client.call_tool("get_dashboard_data", {})).structured_content
    emea = (await client.call_tool("get_dashboard_data", {"region": "EMEA"})).structured_content
    assert emea["filters"]["region"] == "EMEA"
    assert 0 < emea["summary"]["revenue"] < all_["summary"]["revenue"]


async def test_open_dashboard_returns_applied_filters_and_data(client):
    res = (await client.call_tool("open_sales_dashboard", {"region": "NA"})).structured_content
    assert res["applied_filters"]["region"] == "NA"
    assert res["data"]["summary"]["revenue"] > 0


async def test_view_backing_tools_expose_required_keys(client):
    # Each tab renders from its own granular tool. Guard the exact keys the UI reads
    # so a query refactor can't silently break a view. (list tools → {"result": [...]})
    products = (await client.call_tool("top_products", {})).structured_content["result"]
    assert products and {"product", "category", "revenue", "units"} <= set(products[0])

    reps = (await client.call_tool("sales_by_rep", {})).structured_content["result"]
    assert reps and {"rep", "region", "revenue", "orders"} <= set(reps[0])

    months = (await client.call_tool("sales_by_month", {})).structured_content["result"]
    assert months and {"month", "revenue"} <= set(months[0])

    regions = (await client.call_tool("sales_by_region", {})).structured_content["result"]
    assert regions and {"region", "revenue"} <= set(regions[0])

    orders = (await client.call_tool("list_orders", {})).structured_content["result"]
    assert orders and {"date", "customer", "region", "rep", "units", "total"} <= set(orders[0])

    summary = (await client.call_tool("get_sales_summary", {})).structured_content
    assert {"revenue", "orders", "aov", "units", "deltas"} <= set(summary)
