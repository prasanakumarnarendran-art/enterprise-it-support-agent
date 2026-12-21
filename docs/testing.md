# Step 13 · Verification guide

## Repeat the suite

Use Windows PowerShell from the repository root, with Python 3.11, Node.js LTS, Microsoft Edge, the configured development PostgreSQL database and a project virtual environment. Use a dedicated development database. The tests roll back account, conversation and ticket rows. PostgreSQL sequences can advance.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-test.txt
npm.cmd ci --prefix frontend
.\verify.ps1
```

The script checks Python dependency consistency, runs pytest with backend statement and branch coverage, builds the TypeScript application, then runs Playwright. It stops on failure. The browser tests start their own FastAPI server on port 8199 and start or reuse Vite on port 5173. Leave port 8199 free. No live AI key is needed.

## What the tests establish

| Area | Evidence |
| --- | --- |
| API contract | OpenAPI authentication declarations, anonymous access denial, required fields, length and pagination boundaries, server-controlled ownership and redacted validation errors |
| Authentication | Registration, Argon2 storage, duplicate email, login, session expiration, logout, per-session revocation and private response headers |
| Memory and isolation | Priya and Arjun receive independent model inputs. A second login restores the correct history. Other accounts cannot read chats, sessions, tickets, approvals or usage records. |
| Agents | Simulated Wi-Fi and VPN tools, conditional routing, tool results, direct chat, long conversation excerpts and failure handling |
| Approval | A separate process writes a checkpoint. A new process resumes it. Expiry, denial, invalid decisions, retries and competing approvals are checked. |
| Monitoring | Timing, usage totals across model calls, cost estimates, exporter failure handling and account-specific results |
| Browser | Desktop and phone widths, employee registration, chat switching, reload, ticket review, dismissal, approval, usage and sign-out |

## Dependency checks

Run `npm.cmd audit --prefix frontend` for the npm lockfile. For Python, install pip-audit in a separate tooling environment and run `pip-audit --path .venv\Lib\site-packages` from the project root. These checks query public advisory data using dependency names and versions. Repeat after upgrades.

## Scope

The app uses real PostgreSQL queries, local SQLite checkpoints and real JWT authentication in integration tests. Some individual tests override authentication to isolate a handler. External model responses, provider failures and hosted telemetry are simulated. The tests verify context delivery without judging a live model's answer. Chat recovery uses a session reset and a new login. Only the checkpoint test restarts a Python process.

This suite does not certify production readiness. It does not exercise cloud deployment, live billing, production load, multiple API workers, or a penetration test. The development server still uses in-process sessions and requires deployment-level access controls and rate limiting.
