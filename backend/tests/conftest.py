import pytest

from app import approvals


@pytest.fixture(autouse=True)
def isolated_checkpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(approvals, "STORE", tmp_path / "test.sqlite3")
