"""Public API contract and authentication boundaries for the local ASGI app."""
from uuid import uuid4
import re

import httpx
import pytest
from app.main import app
from app import auth

PUBLIC = {("get", "/health"), ("get", "/health/database"),
          ("post", "/login"), ("post", "/register")}
OPERATIONS = {
    (verb, path): spec
    for path, methods in app.openapi()["paths"].items()
    for verb, spec in methods.items()
    if verb in {"get", "post", "patch", "delete", "put"}
}


def test_openapi_contract():
    assert PUBLIC <= OPERATIONS.keys()
    assert {"/chat", "/agent/chat", "/langgraph/chat", "/chats", "/tickets",
            "/sessions", "/usage", "/tickets/requests/{request_id}/decision"} <= set(app.openapi()["paths"])
    ids = [spec["operationId"] for spec in OPERATIONS.values()]
    assert len(ids) == len(set(ids))
    for key, spec in OPERATIONS.items():
        if key in PUBLIC:
            assert not spec.get("security")
        else:
            assert spec["security"] == [{"HTTPBearer": []}]
    for model in ("Profile", "Token", "SessionInfo", "ChatReply", "Ticket"):
        fields = app.openapi()["components"]["schemas"][model]["properties"]
        assert not {"password", "password_hash", "api_key"} & fields.keys()


@pytest.mark.anyio
@pytest.mark.parametrize("method,path", sorted(OPERATIONS.keys() - PUBLIC))
async def test_anonymous_access_denied(method, path):
    url = re.sub(r"{[^}]+}", str(uuid4()), path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as client:
        response = await client.request(method, url, json={} if method == "post" else None)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.anyio
@pytest.mark.parametrize("path,body", [
    ("/register", {"name": "   ", "email": "person@example.com"}),
    ("/register", {"name": "Employee", "email": "invalid"}),
    ("/login", {"email": "invalid"}),
    ("/register", {"name": "Employee", "email": "person@example.com", "role": "admin"}),
])
async def test_invalid_account_input(client, path, body):
    secret = uuid4().hex
    result = await client.post(path, json={**body, "password": secret})
    assert result.status_code == 422
    assert secret not in result.text
    assert all(set(item) <= {"loc", "msg", "type"} for item in result.json()["detail"])


@pytest.mark.anyio
async def test_request_limits_and_server_assigned_ownership(client, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, auth.current_session, lambda: (uuid4(), "test"))
    for path in ("/chat", "/agent/chat", "/langgraph/chat"):
        for body in ({"message": "x"*4001}, {"message": " "}, {"message": "a\x00b"},
                     {"message": "hello", "user_id": str(uuid4())}, {"message": "hi", "chat_id": "invalid"}):
            assert (await client.post(path, json=body)).status_code == 422
    for url in ("/chats?limit=0", "/tickets?offset=-1", "/tickets?limit=101",
                "/chats/not-a-uuid/messages", "/tickets/bad-id"):
        assert (await client.get(url)).status_code == 422
    for body in ({"description": " "}, {"description": "x"*2001},
                 {"description": "test", "approved_at": "now"}):
        assert (await client.post("/tickets/requests", json=body)).status_code == 422
    for body in ({}, {"decision": "yes"}, {"decision": "approve", "description": "changed"}):
        result = await client.post(f"/tickets/requests/{uuid4()}/decision", json=body)
        assert result.status_code == 422


@pytest.mark.anyio
async def test_expired_login_requires_sign_in(client, monkeypatch):
    credentials = {"email": f"{uuid4()}@example.com", "password": uuid4().hex}
    assert (await client.post("/register", json=dict(credentials, name="Employee"))).status_code == 201
    monkeypatch.setattr(auth, "lifetime", -1)
    result = await client.post("/login", json=credentials)
    assert result.headers["cache-control"] == "no-store"
    client.headers["Authorization"] = "Bearer " + result.json()["access_token"]
    for path in ("/me", "/sessions", "/usage", "/tickets/requests", "/chats"):
        assert (await client.get(path)).status_code == 401
