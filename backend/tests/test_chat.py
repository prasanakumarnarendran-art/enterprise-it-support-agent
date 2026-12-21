import json
from uuid import uuid4

import httpx
import pytest

from app import auth, llm, langchain_agent
from app.main import app


@pytest.mark.anyio
@pytest.mark.parametrize("path,tool", [("/chat", None), ("/agent/chat", "diagnose_wifi"),
                                       ("/agent/chat", "diagnose_vpn"),
                                       ("/agent/chat", "prepare_ticket")])
async def test_chat(monkeypatch, path, tool):
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body["store"] is False
        if tool and len(requests) == 1:
            args = {"description": "Wi-Fi keeps dropping"} if tool == "prepare_ticket" else {}
            assert tool in [entry["name"] for entry in body["tools"]]
            return httpx.Response(200, json={
                "id": "resp_tool", "object": "response", "status": "completed",
                "model": "test", "created_at": 1700000000,
                "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                "output": [{"type": "function_call", "name": tool, "arguments": json.dumps(args),
                            "call_id": "call_test", "id": "fc_test", "status": "completed"}],
            })
        return httpx.Response(200, json={
            "model": "test", "created_at": 1700000000,
            "usage": {"input_tokens": 20, "output_tokens": 7, "total_tokens": 27},
            "id": "resp_test", "object": "response", "status": "completed",
            "output": [{"type": "message", "role": "assistant", "id": "msg_test",
                        "status": "completed", "content": [
                            {"type": "output_text", "text": "Try reconnecting.", "annotations": []}
                        ]}],
        })

    sdk = llm.OpenAI
    chat_model = langchain_agent.ChatOpenAI
    monkeypatch.setattr(langchain_agent, "ChatOpenAI", lambda **kwargs: chat_model(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(respond))))
    monkeypatch.setattr(llm, "OpenAI", lambda **kwargs: sdk(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(respond))))
    monkeypatch.setattr(llm, "dotenv_values", lambda path: {})
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        def user():
            return conn.execute(
                "INSERT INTO users(name,email,password_hash) VALUES ('test',%s,'disabled') RETURNING id",
                (f"{uuid4()}@example.com",),
            ).fetchone()[0]

        first, second = user(), user()
        app.dependency_overrides[auth.database] = Transaction
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                data = {"message": "VPN is down" if tool == "diagnose_vpn" else "Wi-Fi is down"}
                if tool == "prepare_ticket":
                    data = {"message": "Open a ticket for my Wi-Fi problem"}
                assert (await client.post(path, json=data)).status_code == 401
                app.dependency_overrides[auth.current_session] = lambda: (first, "one")
                assert (await client.post(path, json={"message": "  "})).status_code == 422
                assert (await client.post(path, json=data)).status_code == 503
                assert not conn.execute("SELECT 1 FROM chats WHERE user_id=%s", (first,)).fetchone()
                monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
                r = await client.post(path, json=data)
                assert r.status_code == 200
                latest, failed = (await client.get("/usage")).json()
                assert failed["status"] == 503
                assert latest["status"] == 200
                assert latest["calls"] == (2 if tool else 1)
                assert latest["input_tokens"] == (30 if tool else 20)
                assert latest["output_tokens"] == (12 if tool else 7)
                if tool:
                    assert latest["tools"][0]["name"] == tool
                if tool == "prepare_ticket":
                    item = r.json()["ticket_request"]
                    assert item["chat_id"] == r.json()["chat_id"]
                    assert item["description"] == "Wi-Fi keeps dropping"
                    assert (await client.get("/tickets/" + item["request_id"])).status_code == 404
                    decision = "/tickets/requests/" + item["request_id"] + "/decision"
                    assert (await client.post(decision, json={"decision": "decline"})).json() == "declined"
                    return
                assert r.json()["reply"].endswith("Try reconnecting.")
                if tool:
                    assert "Simulated diagnostic" in r.json()["reply"]
                    outputs = [m["output"] for m in requests[1]["input"]
                               if m.get("type") == "function_call_output"]
                    assert len(outputs) == 1
                    assert ("weak Wi-Fi" if tool == "diagnose_wifi" else "VPN session") in outputs[0]
                follow = {"message": "What next?", "chat_id": r.json()["chat_id"]}
                assert (await client.post(path, json=follow)).status_code == 200
                history = json.dumps(requests[-1]["input"], ensure_ascii=False)
                assert data["message"] in history and follow["message"] in history
                assert "Try reconnecting." in history
                app.dependency_overrides[auth.current_session] = lambda: (second, "two")
                assert (await client.post(path, json=follow)).status_code == 404
                assert len(requests) == (3 if tool else 2)
        finally:
            app.dependency_overrides.clear()
            conn.rollback()
