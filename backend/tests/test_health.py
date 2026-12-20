import httpx
import pytest

from app.main import app


@pytest.mark.anyio
async def test_health():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


@pytest.mark.anyio
@pytest.mark.parametrize("available", [True, False])
async def test_database_health(monkeypatch, available):
    def check():
        if not available:
            raise RuntimeError("private configuration")

    monkeypatch.setattr("app.main.check_database", check)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health/database")
    assert response.status_code == (200 if available else 503)
    assert "private configuration" not in response.text
