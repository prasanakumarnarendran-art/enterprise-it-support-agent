import secrets
from uuid import uuid4

import httpx
import pytest

from app import auth
from app.main import app


@pytest.mark.anyio
async def test_auth():
    # Roll back even explicit commits inside the endpoints.
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute
            def commit(self):
                pass

        app.dependency_overrides[auth.database] = Transaction
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://test") as client:
                await exercise(client, conn)
        finally:
            app.dependency_overrides.pop(auth.database)
            conn.rollback()


async def exercise(client, conn):
    assert (await client.get("/me")).status_code == 401
    bad = await client.post("/register", json={"password": "shortsecret"})
    assert bad.status_code == 422 and "shortsecret" not in bad.text
    tokens = []
    for name in ("Priya", "Arjun"):
        data = {"email": f"{uuid4()}@example.com", "password": secrets.token_urlsafe(20)}
        account = dict(data, name=name)
        r = await client.post("/register", json=account)
        assert r.status_code == 201
        assert set(r.json()) == {"id", "name", "email"}
        digest = conn.execute("SELECT password_hash FROM users WHERE email=%s",
                              (data["email"],)).fetchone()[0]
        assert digest.startswith("$argon2id$")
        account["email"] = data["email"].upper()
        assert (await client.post("/register", json=account)).status_code == 409
        wrong = dict(data, password=secrets.token_urlsafe(20))
        assert (await client.post("/login", json=wrong)).status_code == 401
        login = await client.post("/login", json=data)
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        tokens.append(headers)
        assert (await client.get("/me", headers=headers)).json() == r.json()
    assert (await client.post("/logout", headers=tokens[0])).status_code == 204
    assert (await client.get("/me", headers=tokens[0])).status_code == 401
    assert (await client.get("/me", headers=tokens[1])).json()["name"] == "Arjun"
    assert (await client.post("/logout", headers=tokens[1])).status_code == 204
