import pytest

from app import approvals, monitoring


@pytest.fixture(autouse=True)
def isolated_checkpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(approvals, "STORE", tmp_path / "test.sqlite3")
    monkeypatch.setattr(monitoring, "STORE", tmp_path / "usage.sqlite3")
    monkeypatch.setattr(monitoring, "settings", lambda: {})
    monitoring.smith.cache_clear()
    monitoring.providers.cache_clear()
