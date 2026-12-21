"""End-to-end HTTP checks with real authentication, PostgreSQL and local checkpoints."""
from uuid import uuid4
import asyncio

import httpx
import pytest

from app import auth, chat, llm


async def account(client, name):
    data = {"email": f"{uuid4()}@example.com", "password": uuid4().hex}
    assert (await client.post("/register", json=dict(data, name=name))).status_code == 201
    return data


async def login(client, data):
    result = await client.post("/login", json=data)
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["access_token"]}


@pytest.mark.anyio
async def test_two_employee_workflow(client, monkeypatch):
    # Deterministic model stub proves which context reaches the model.
    def recall(messages):
        return messages[0]["content"]

    monkeypatch.setattr(chat, "generate", recall)
    priya = await account(client, "Priya")
    arjun = await account(client, "Arjun")
    first = await login(client, priya)
    second = await login(client, arjun)
    for name, headers in (("Priya", first), ("Arjun", second)):
        intro = f"My name is {name}"
        result = await client.post("/chat", headers=headers, json={"message": intro})
        cid = result.json()["chat_id"]
        again = await client.post("/chat", headers=headers, json={
            "chat_id": cid, "message": "What is my name?"})
        assert again.json()["reply"] == intro
    response = await client.post("/langgraph/chat", headers=first,
                                 json={"message": "Open a ticket for Wi-Fi failure"})
    preview = response.json()["ticket_request"]
    decision = f"/tickets/requests/{preview['request_id']}/decision"
    history = f"/chats/{preview['chat_id']}/messages"
    assert (await client.get(history, headers=second)).status_code == 404
    assert (await client.get("/tickets/requests", headers=second)).json() == []
    assert (await client.get("/tickets", headers=first)).json() == []
    assert (await client.post(decision, headers=second, json={"decision":"approve"})).status_code == 404
    # Simulate the loss of process-local sessions independently of database data.
    auth.sessions.clear()
    assert (await client.get(history, headers=first)).status_code == 401
    first = await login(client, priya)
    second = await login(client, arjun)
    assert len((await client.get(history, headers=first)).json()) == 2
    assert (await client.get("/tickets/requests", headers=first)).json() == [preview]
    ticket = await client.post(decision, headers=first, json={"decision":"approve"})
    assert ticket.json()["status"] == "open"
    assert (await client.post(decision, headers=first, json={"decision":"approve"})).status_code == 404
    assert (await client.get("/tickets", headers=first)).json() == [ticket.json()]
    url = "/tickets/" + ticket.json()["ticket_id"]
    assert (await client.get(url, headers=second)).status_code == 404
    assert (await client.get(url, headers=first)).json() == ticket.json()
    own = (await client.get("/usage", headers=first)).json()
    other = (await client.get("/usage", headers=second)).json()
    assert any(e["route"] == "draft" for e in own)
    assert all(e["route"] != "draft" for e in other)


@pytest.mark.anyio
@pytest.mark.parametrize("outcome,expected", [
    ("timeout", 504), ("quota", 429), ("unavailable", 502), ("incomplete", 502),
])
async def test_model_failure_keeps_history_clean(client, monkeypatch, outcome, expected):
    headers = await login(client, await account(client, "Employee"))
    private = uuid4().hex
    monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
    sdk = llm.OpenAI

    def respond(request):
        if outcome == "timeout":
            raise httpx.ReadTimeout(private, request=request)
        if outcome == "incomplete":
            return httpx.Response(200, json={"id":"resp_test", "status":"incomplete",
                                            "object":"response", "output":[]})
        return httpx.Response(429 if outcome == "quota" else 503,
                              json={"error": {"message": private}})

    def stub(**kwargs):
        kwargs["max_retries"] = 0
        return sdk(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(respond)))

    monkeypatch.setattr(llm, "OpenAI", stub)
    response = await client.post("/chat", headers=headers, json={"message": private})
    assert response.status_code == expected
    assert private not in response.text
    assert (await client.get("/chats", headers=headers)).json() == []
    usage = await client.get("/usage", headers=headers)
    assert private not in usage.text
    assert usage.json()[0]["status"] == expected
    assert usage.json()[0]["estimated_usd"] is None


@pytest.mark.anyio
async def test_competing_approvals_create_one_ticket(client):
    headers = await login(client, await account(client, "Employee"))
    preview = await client.post("/tickets/requests", headers=headers,
                                json={"description": "VPN issue"})
    path = f"/tickets/requests/{preview.json()['request_id']}/decision"
    results = await asyncio.gather(*(
        client.post(path, headers=headers, json={"decision": "approve"}) for _ in range(2)
    ))
    assert sorted(r.status_code for r in results) == [200, 404]
    assert len((await client.get("/tickets", headers=headers)).json()) == 1
    assert (await client.get("/tickets/requests", headers=headers)).json() == []


@pytest.mark.anyio
async def test_no_storage_of_private_responses(client):
    headers = await login(client, await account(client, "Employee"))
    for path in ("/me", "/chats", "/sessions", "/tickets", "/tickets/requests", "/usage"):
        result = await client.get(path, headers=headers)
        assert result.status_code == 200
        assert result.headers.get("cache-control") == "no-store", path
        assert result.headers.get("x-content-type-options") == "nosniff"


@pytest.mark.anyio
async def test_database_outage_is_sanitized(monkeypatch):
    from app.main import app
    from app import database
    private = uuid4().hex

    def unavailable():
        raise database.psycopg.OperationalError(private)

    monkeypatch.setattr(auth, "connect", unavailable)
    monkeypatch.setattr(database, "connect", unavailable)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as http:
        health = await http.get("/health/database")
        login_result = await http.post("/login", json={"email": "test@example.com", "password": private})
        for response in (health, login_result):
            assert response.status_code == 503
            assert private not in response.text
        assert (await http.get("/health")).status_code == 200
