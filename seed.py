"""Entrypoint: `uv run seed.py` → builds the deterministic SQLite database."""

from sales_dashboard.seed import main

if __name__ == "__main__":
    main()
