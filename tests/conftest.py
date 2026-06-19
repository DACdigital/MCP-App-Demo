import os

import pytest
import pytest_asyncio
from fastmcp import Client


@pytest.fixture(scope="session", autouse=True)
def seeded_db(tmp_path_factory):
    """Seed one temp SQLite DB for the whole test session via $MCP_DB_PATH."""
    db_path = tmp_path_factory.mktemp("db") / "sales.db"
    os.environ["MCP_DB_PATH"] = str(db_path)
    from sales_dashboard.seed import main as seed_main

    seed_main()
    yield db_path
    os.environ.pop("MCP_DB_PATH", None)


@pytest_asyncio.fixture
async def client():
    """In-memory FastMCP client bound to the server object (no network)."""
    from sales_dashboard.server import mcp

    async with Client(mcp) as c:
        yield c
