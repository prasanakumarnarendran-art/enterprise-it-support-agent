# Enterprise IT Support Operations Agent

This React, TypeScript and Tailwind CSS client uses the local FastAPI server.

## Run from the project root

Start PostgreSQL and the configured backend in one PowerShell terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

In a second terminal, use Node.js LTS and run

```powershell
cd frontend
npm ci
npm run dev
```

Open [the app](http://127.0.0.1:5173). Create an account with a password of 12 to 128 characters or sign in. The tab keeps its token in session storage. Sign out after use. Restarting FastAPI invalidates logins.

* Choose a conversation to resume it or select New chat. The server creates a chat when the first message succeeds. Switch between LangChain, LangGraph and direct chat using the control below the message. Try “My VPN is down” in LangGraph without an API key.
* New ticket opens a preview. Only Approve & create submits it. My tickets shows pending approvals and saved tickets. Reopen a preview within 15 minutes, even after a server restart.
* Active sessions lets you sign out individual logins.

Only AI messages require an OpenAI key. Keep it in backend/.env. Never put secrets in frontend configuration. Vite proxies /api/ to port 8000 during development. A deployed build needs an equivalent reverse proxy.

## Check the client

Run `npm run build` for type checking and a production build. Run `npm test` from this directory on Windows with Edge and the configured project virtual environment. Playwright uses a temporary backend on port 8199 with simulated model replies and rolls back its PostgreSQL transaction. The tests exercise desktop and mobile layouts.
