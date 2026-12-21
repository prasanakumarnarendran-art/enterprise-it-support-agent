from uuid import uuid4

import httpx
import pytest

from app import auth, approvals
from app.langchain_agent import ticket_tools
from app.langgraph_agent import run_graph
from app.main import app


@pytest.mark.anyio
async def test_ticket_lifecycle():
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        def employee():
            return conn.execute(
                "INSERT INTO users(name,email,password_hash) VALUES ('Test',%s,'disabled') RETURNING id",
                (f"{uuid4()}@example.com",),
            ).fetchone()[0]

        owner, other = employee(), employee()
        app.dependency_overrides[auth.database] = Transaction
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                await lifecycle(client, conn, owner, other)
        finally:
            app.dependency_overrides.clear()
            conn.rollback()


async def lifecycle(client, conn, owner, other):
    base = "/tickets/requests"
    approve = {"decision": "approve"}
    data = {"description": "VPN stopped working"}
    assert (await client.post(base, json=data)).status_code == 401
    app.dependency_overrides[auth.current_session] = lambda: (owner, "one")
    assert (await client.post(base, json={**data, **approve})).status_code == 422
    for action in ("decline", "expire", "approve"):
        response = await client.post(base, json=data)
        assert response.status_code == 201
        request_id = response.json()["request_id"]
        decide = f"{base}/{request_id}/decision"
        track = f"/tickets/{request_id}"
        assert (await client.get(track)).status_code == 404
        assert (await client.get(base)).json() == [response.json()]
        if action == "expire":
            with approvals.storage() as (saver, _), saver.conn:
                saver.conn.execute("UPDATE reviews SET expires=0 WHERE thread=?", (request_id,))
            assert (await client.post(decide, json=approve)).status_code == 410
            continue
        app.dependency_overrides[auth.current_session] = lambda: (other, "two")
        assert (await client.get(base)).json() == []
        assert (await client.post(decide, json=approve)).status_code == 404
        app.dependency_overrides[auth.current_session] = lambda: (owner, "one")
        assert (await client.post(decide, json={**approve, **data})).status_code == 422
        result = await client.post(decide, json={"decision": action})
        assert result.status_code == 200
        assert (await client.get(base)).json() == []
        assert (await client.post(decide, json=approve)).status_code == 404
        if action == "decline":
            assert (await client.get(track)).status_code == 404
            continue
        ticket = result.json()
        assert ticket["status"] == "open" and ticket["description"] == data["description"]
        assert (await client.get(track)).json() == ticket
        assert (await client.get("/tickets")).json() == [ticket]
        args = {"ticket_id": request_id}
        assert "is open" in ticket_tools(conn, owner)[1].invoke(args)
        assert "not found" in ticket_tools(conn, other)[1].invoke(args)
        query = [{"role": "user", "content": f"Track ticket {request_id}"}]
        assert "is open" in run_graph(query, conn, owner)[0]
        assert run_graph(query, conn, other) == ("Ticket not found.", None)
        app.dependency_overrides[auth.current_session] = lambda: (other, "two")
        assert (await client.get(track)).status_code == 404
        foreign = {**data, "chat_id": ticket["chat_id"]}
        assert (await client.get("/tickets")).json() == []
        assert (await client.post(base, json=foreign)).status_code == 404
    assert conn.execute("SELECT count(*) FROM tickets WHERE user_id=%s", (owner,)).fetchone()[0] == 1
