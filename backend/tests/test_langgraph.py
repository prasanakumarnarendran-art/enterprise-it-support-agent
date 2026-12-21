from uuid import uuid4

import httpx
import pytest

from app import auth, langgraph_agent
from app.main import app


@pytest.mark.parametrize("text,route,expected", [
    ("My Wi-Fi keeps dropping", "wifi", "weak Wi-Fi"),
    ("VPN won't connect", "vpn", "VPN session expired"),
    ("Wi-Fi or VPN?", "clarify", "Which connection"),
    ("Track my ticket", "clarify", "ticket ID"),
    ("Open a ticket", "clarify", "description"),
    ("Do not open a ticket", "clarify", "To request help"),
])
def test_routes(text, route, expected):
    result = langgraph_agent.workflow.invoke({"messages": [{"role": "user", "content": text}]})
    assert result["route"] == route
    assert expected in result["reply"]
    assert not result.get("draft")


@pytest.mark.anyio
async def test_graph_api(monkeypatch):
    prompts = []

    def model(messages):
        prompts.append(messages)
        return "General support"

    monkeypatch.setattr(langgraph_agent, "generate", model)
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        owner = conn.execute(
            "INSERT INTO users(name,email,password_hash) VALUES ('test',%s,'disabled') RETURNING id",
            (f"{uuid4()}@example.com",),
        ).fetchone()[0]
        app.dependency_overrides[auth.database] = Transaction
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                path = "/langgraph/chat"
                data = {"message": "Open a ticket for VPN disconnects"}
                assert (await client.post(path, json=data)).status_code == 401
                app.dependency_overrides[auth.current_session] = lambda: (owner, "one")
                response = await client.post(path, json=data)
                assert response.status_code == 200
                draft = response.json()["ticket_request"]
                assert draft["description"] == "VPN disconnects"
                assert not prompts
                follow = {"chat_id": draft["chat_id"], "message": "What did I say?"}
                assert (await client.post(path, json=follow)).status_code == 200
                assert prompts[0][0]["content"] == data["message"]
                assert not conn.execute("SELECT 1 FROM tickets WHERE user_id=%s", (owner,)).fetchone()
                decision = f"/tickets/requests/{draft['request_id']}/decision"
                app.dependency_overrides[auth.current_session] = lambda: (uuid4(), "two")
                assert (await client.post(path, json=follow)).status_code == 404
                assert len(prompts) == 1
                assert (await client.post(decision, json={"decision": "approve"})).status_code == 404
                app.dependency_overrides[auth.current_session] = lambda: (owner, "one")
                ticket = await client.post(decision, json={"decision": "approve"})
                assert ticket.json()["status"] == "open"
        finally:
            app.dependency_overrides.clear()
            conn.rollback()
