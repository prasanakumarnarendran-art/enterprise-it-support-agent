import json
from uuid import uuid4

import httpx
import pytest

from app import auth, llm
from app.main import app


@pytest.mark.anyio
async def test_chat(monkeypatch):
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body["store"] is False
        return httpx.Response(200, json={
            "id": "resp_test", "object": "response", "status": "completed",
            "output": [{"type": "message", "role": "assistant", "id": "msg_test",
                        "status": "completed", "content": [
                            {"type": "output_text", "text": "Check the Wi-Fi icon.", "annotations": []}
                        ]}],
        })

    sdk = llm.OpenAI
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
                data = {"message": "Wi-Fi is down"}
                assert (await client.post("/chat", json=data)).status_code == 401
                app.dependency_overrides[auth.current_session] = lambda: (first, "one")
                assert (await client.post("/chat", json={"message": "  "})).status_code == 422
                assert (await client.post("/chat", json=data)).status_code == 503
                assert not conn.execute("SELECT 1 FROM chats WHERE user_id=%s", (first,)).fetchone()
                monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
                r = await client.post("/chat", json=data)
                assert r.status_code == 200
                assert r.json()["reply"] == "Check the Wi-Fi icon."
                follow = {"message": "What next?", "chat_id": r.json()["chat_id"]}
                assert (await client.post("/chat", json=follow)).status_code == 200
                assert [m["content"] for m in requests[-1]["input"]] == [
                    data["message"], r.json()["reply"], follow["message"]]
                app.dependency_overrides[auth.current_session] = lambda: (second, "two")
                assert (await client.post("/chat", json=follow)).status_code == 404
                assert len(requests) == 2
        finally:
            app.dependency_overrides.clear()
            conn.rollback()
