import secrets
from uuid import uuid4

import httpx
import pytest

from app import auth, chat
from app.main import app


@pytest.mark.anyio
async def test_memory_and_sessions(monkeypatch):
    prompts = []

    def model(messages):
        prompts.append(messages)
        return "Recorded"

    monkeypatch.setattr(chat, "generate", model)
    monkeypatch.setattr(auth, "sessions", {})
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        app.dependency_overrides[auth.database] = Transaction
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                await exercise(client, prompts)
        finally:
            app.dependency_overrides.pop(auth.database)
            conn.rollback()


async def exercise(client, prompts):
    async def login(data):
        response = await client.post("/login", json=data)
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    async def register(name):
        data = {"email": f"{uuid4()}@example.com", "password": secrets.token_urlsafe(20)}
        r = await client.post("/register", json=dict(data, name=name))
        assert r.status_code == 201
        return data

    assert (await client.get("/chats")).status_code == 401
    assert (await client.get("/sessions")).status_code == 401
    priya = await register("Priya")
    first, second = await login(priya), await login(priya)
    arjun = await login(await register("Arjun"))
    sessions = (await client.get("/sessions", headers=first)).json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    target = "/sessions/" + next(s["session_id"] for s in sessions if not s["current"])
    assert (await client.delete(target, headers=arjun)).status_code == 404
    assert (await client.delete(target, headers=first)).status_code == 204
    assert (await client.get("/chats", headers=second)).status_code == 401

    created = await client.post("/chats", headers=first, json={"title": "Wi-Fi"})
    assert created.status_code == 201
    cid = created.json()["chat_id"]
    url = f"/chats/{cid}/messages"
    assert (await client.get(url, headers=first)).json() == []
    assert (await client.get("/chats", headers=arjun)).json() == []
    assert (await client.get(url, headers=arjun)).status_code == 404
    for text in ["My name is Priya"] + [f"Question {i}" for i in range(5)]:
        r = await client.post("/chat", headers=first, json={"chat_id": cid, "message": text})
        assert r.status_code == 200
    assert (await client.post("/logout", headers=first)).status_code == 204
    assert (await client.get(url, headers=first)).status_code == 401
    again = await login(priya)
    assert (await client.get("/chats", headers=again)).json() == [created.json()]
    ask = {"chat_id": cid, "message": "What is my name?"}
    assert (await client.post("/chat", json=ask, headers=again)).status_code == 200
    assert len(prompts[-1]) == 12
    assert "Priya" in prompts[-1][0]["content"]
    assert prompts[-1][-1]["content"] == ask["message"]
    latest = (await client.get(url, params={"limit": 2}, headers=again)).json()
    assert [m["content"] for m in latest] == [ask["message"], "Recorded"]
    older = (await client.get(url, params={"before_id": latest[0]["id"]}, headers=again)).json()
    assert len(older) == 12 and older[0]["content"] == "My name is Priya"
    assert (await client.get(url, headers=arjun)).status_code == 404
    for headers in (again, arjun):
        r = await client.post("/chat", json={"message": "New topic"}, headers=headers)
        assert r.status_code == 200
        assert prompts[-1] == [{"role": "user", "content": "New topic"}]
