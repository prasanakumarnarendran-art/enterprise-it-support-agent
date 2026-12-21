"""Read-only readiness checks. --exercise writes sample records in disposable CI only."""
import argparse
import json
from secrets import token_urlsafe
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from uuid import uuid4


def check(base, exercise=False):
    def request(path, data=None, token=None, expected=200):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = Request(base + path, json.dumps(data).encode() if data is not None else None,
                      headers=headers)
        try:
            response = urlopen(req, timeout=20)
        except HTTPError as exc:
            response = exc
        with response:
            if response.status != expected:
                raise RuntimeError(f"{path} returned {response.status}, expected {expected}")
            body = response.read()
            return json.loads(body) if path.startswith("/api/") and body else body

    if b"Enterprise IT Support Operations Agent" not in request("/"):
        raise RuntimeError("Frontend did not load")
    if request("/api/health/database")["status"] != "healthy":
        raise RuntimeError("Database unavailable")
    request("/api/me", expected=401)
    print("Web, reverse proxy, PostgreSQL and anonymous access checks passed")
    if exercise:
        credentials = dict(email=f"{uuid4()}@example.com", password=token_urlsafe(30))
        request("/api/register", dict(credentials, name="CI Employee"), expected=201)
        token = request("/api/login", credentials)["access_token"]
        answer = request("/api/langgraph/chat", {"message": "My VPN is down"}, token)
        if "Simulation:" not in answer["reply"]:
            raise RuntimeError("Diagnostic route failed")
        draft = request("/api/tickets/requests", {"description": "VPN test",
                        "chat_id": answer["chat_id"]}, token, 201)
        decision = "/api/tickets/requests/" + draft["request_id"] + "/decision"
        ticket = request(decision, {"decision": "approve"}, token)
        if request("/api/tickets/" + ticket["ticket_id"], token=token)["status"] != "open":
            raise RuntimeError("Ticket tracking failed")
        if not request("/api/usage", token=token):
            raise RuntimeError("Telemetry unavailable")
        request("/api/logout", {}, token, 204)
        request("/api/me", token=token, expected=401)
        print("Account, diagnostic, approval, tracking, usage and logout checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--exercise", action="store_true")
    args = parser.parse_args()
    check(f"http://127.0.0.1:{args.port}", args.exercise)
