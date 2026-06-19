from sales_dashboard.db import connect


def test_seeded_db_fixture_has_data():
    # `seeded_db` is autouse+session — env is already pointed at a temp seeded DB.
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 100
        assert conn.execute("SELECT COUNT(*) FROM regions").fetchone()[0] == 3
