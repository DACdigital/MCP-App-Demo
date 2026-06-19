from sales_dashboard import config
from sales_dashboard.db import connect
from sales_dashboard.seed import main as seed_main


def test_seed_writes_to_env_path(monkeypatch, tmp_path):
    target = tmp_path / "seeded.db"
    monkeypatch.setenv("MCP_DB_PATH", str(target))
    seed_main()
    assert target.exists()
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 0
