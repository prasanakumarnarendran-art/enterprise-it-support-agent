# Enterprise IT Support Operations Agent

## Run with Docker Compose

With Docker Desktop running in Linux container mode, open the repository root in PowerShell. Install Python 3 first if needed.

```powershell
python deploy/init_secrets.py
docker compose up -d --build --wait --wait-timeout 180
python deploy/smoke.py
```

Open [the Docker app](http://127.0.0.1:8080). Register a new employee in the separate Docker database, choose **LangGraph agent**, and try “My VPN is down”. No model key is needed for this simulated check. See the [deployment guide](docs/deployment.md) for configuration, CI/CD and private EC2 deployment.

```mermaid
flowchart LR
    Employee --> Web[React and Nginx]
    Web -->|/api| API[FastAPI]
    API --> Auth[JWT sessions and ownership checks]
    API --> DB[(PostgreSQL)]
    API --> Direct[Direct chat]
    API --> LC[LangChain]
    API --> LG[LangGraph]
    Direct --> OpenAI
    LC --> OpenAI
    LG --> OpenAI
    LG --> Tools[Diagnostics and tickets]
    LC --> Tools
    Tools --> Review[Employee approval]
    Review --> Checkpoints[(SQLite checkpoints)]
    Review --> DB
    API --> Usage[Local usage and optional tracing]
```

## Implementation

The API provides account registration, login, profile lookup, logout, health checks, direct chat, a LangChain agent and a [custom LangGraph workflow](docs/langgraph.md).

## Employee web app

For the complete backend, API, privacy and browser test procedure, see [Step 13 testing](docs/testing.md).

Open **My usage** to see chat latency, model tokens, estimated cost and tool timings. See [monitoring setup](docs/monitoring.md) for optional LangSmith and OpenTelemetry exports.

Start FastAPI on port 8000 using the instructions below. In a second terminal, run `cd frontend`, `npm ci`, then `npm run dev`. Open [Enterprise IT Support Operations Agent](http://127.0.0.1:5173). See the [frontend guide](frontend/README.md) for the workflow and tests.

## Try authentication in Swagger

1. Expand POST /register and choose Try it out. Supply name, email and a new password of 12 to 128 characters in the request body.
2. Use POST /login with the same email and password.
3. Copy the access_token value into Authorize without quotes or a Bearer prefix.
4. Run GET /me to view the current profile.
5. Run POST /logout to revoke that session. GET /me should now return 401.

Accounts persist in PostgreSQL. This local single-process build uses an in-memory signing key and session list. Sessions end after 30 minutes, on logout or on server restart. Keep the API on localhost. Shared session storage and login rate limits are still needed before deployment.

## Conversations and sessions

Follow the [Step 8 walkthrough](docs/memory.md) to create and resume chats, browse saved messages and revoke individual sessions.

## Ask an IT question

Add OPENAI_API_KEY to backend/.env without replacing IT_DB_PASSWORD. See backend/.env.example for the optional OPENAI_MODEL setting. Never commit the key. The default is gpt-6-luna. A live request requires model access and can incur API charges.

After authorization, use POST /chat with `{"message":"My Wi-Fi keeps disconnecting."}`. To continue, include the returned chat_id in the next request. Both chat routes send the current question, up to 10 recent messages and selected older user excerpts from that conversation to OpenAI with store=false. Avoid sensitive information. Successful exchanges are saved in PostgreSQL. Direct chat provides advice only.

## LangChain support agent

Use POST /agent/chat with the same authorization and request fields as /chat. Try `{"message":"My VPN will not connect."}`. The agent can call diagnose_wifi and diagnose_vpn. These tools return simulated results without contacting a device. They cannot change settings or create tickets. Tool results are sent to the model for the current turn. Only the user message and final reply are saved in PostgreSQL.

The chat tests mock OpenAI HTTP responses and roll back database writes. They exercise both tool calls but cannot verify live model access or tool selection. To test live, use Swagger with your own API key configured on the server.

## Employee ticket approval

See the [ticket walkthrough](docs/tickets.md) for preview, explicit approval or decline, and tracking. The authenticated ticket endpoints work independently of the model.

## Set up PostgreSQL once

Run ` .\.venv\Scripts\python.exe backend\setup_db.py ` in PowerShell. Enter your local postgres password at the hidden prompt. The script creates enterprise_it_support on localhost port 5432 and a separate login named it_support_app. Its generated password is saved in the Git-ignored backend/.env file. Keep this file private.

Check [database health](http://127.0.0.1:8000/health/database) after starting the API. A 503 means configuration or table access needs attention.

## Run locally

From the project root in the VS Code PowerShell terminal, run

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or [the health check](http://127.0.0.1:8000/health). Stop the server with Ctrl+C in its terminal.

## Test

The authentication test needs the configured local PostgreSQL database and rolls back its test accounts.

```powershell
.\.venv\Scripts\python.exe -m pytest backend
```

## Recreate the environment on another computer

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```
