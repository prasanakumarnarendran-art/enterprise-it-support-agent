import pytest

from app import approvals, monitoring, auth, llm
from app.main import app
import httpx


@pytest.fixture(autouse=True)
def isolated_checkpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "sessions", {})
    monkeypatch.setattr(llm, "dotenv_values", lambda path: {})
    for name in ("OPENAI_API_KEY", "OPENAI_MODEL", "LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(approvals, "STORE", tmp_path / "test.sqlite3")
    monkeypatch.setattr(monitoring, "STORE", tmp_path / "usage.sqlite3")
    monkeypatch.setattr(monitoring, "settings", lambda: {})
    monitoring.smith.cache_clear()
    monitoring.providers.cache_clear()


@pytest.fixture
async def client():
    """Exercise the ASGI app using real SQL and roll back even explicit commits."""
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        app.dependency_overrides[auth.database] = Transaction
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as http:
                yield http
        finally:
            app.dependency_overrides.pop(auth.database, None)
            conn.rollback()
