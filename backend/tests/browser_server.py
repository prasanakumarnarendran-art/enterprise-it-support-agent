"""Local browser test harness. Never run on a public interface."""
import uvicorn
from tempfile import TemporaryDirectory
from pathlib import Path
from app import approvals, auth, chat, langgraph_agent, monitoring
from app.main import app

if __name__ == "__main__":
    with TemporaryDirectory() as directory, auth.connect() as conn:
        approvals.STORE = Path(directory) / "browser.sqlite3"
        monitoring.STORE = Path(directory) / "usage.sqlite3"
        monitoring.settings = lambda: {}
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        app.dependency_overrides[auth.database] = Transaction
        chat.run_agent = lambda messages, conn, user_id: ("Test agent reply", None)
        chat.generate = lambda messages: "Test direct reply"
        langgraph_agent.generate = lambda messages: "Test graph reply"
        try:
            uvicorn.run(app, host="127.0.0.1", port=8199, access_log=False)
        finally:
            conn.rollback()
