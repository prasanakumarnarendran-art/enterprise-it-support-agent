# Enterprise IT Support Operations Agent

The API provides account registration, login, profile lookup, logout and health checks. The React interface and agents are planned.

## Try authentication in Swagger

1. Expand POST /register and choose Try it out. Supply name, email and a new password of 12 to 128 characters in the request body.
2. Use POST /login with the same email and password.
3. Copy the access_token value into Authorize without quotes or a Bearer prefix.
4. Run GET /me to view the current profile.
5. Run POST /logout to revoke that session. GET /me should now return 401.

Accounts persist in PostgreSQL. This local single-process build uses an in-memory signing key and session list. Sessions end after 30 minutes, on logout or on server restart. Keep the API on localhost. Shared session storage and login rate limits are still needed before deployment.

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
