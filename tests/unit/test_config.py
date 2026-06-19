from pathlib import Path

from sales_dashboard import config


def test_resolve_db_path_defaults_to_config(monkeypatch):
    monkeypatch.delenv("MCP_DB_PATH", raising=False)
    assert config.resolve_db_path() == config.DB_PATH


def test_resolve_db_path_honours_env(monkeypatch, tmp_path):
    target = tmp_path / "custom.db"
    monkeypatch.setenv("MCP_DB_PATH", str(target))
    assert config.resolve_db_path() == target
    assert isinstance(config.resolve_db_path(), Path)
