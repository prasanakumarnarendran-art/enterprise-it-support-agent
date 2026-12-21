"""Local browser test harness. Never run on a public interface."""
import uvicorn
from app import auth, chat
from app.main import app

if __name__ == "__main__":
    with auth.connect() as conn:
        class Transaction:
            execute = conn.execute

            def commit(self):
                pass

        app.dependency_overrides[auth.database] = Transaction
        chat.run_agent = lambda messages, conn, user_id: ("Test agent reply", None)
        chat.generate = lambda messages: "Test direct reply"
        try:
            uvicorn.run(app, host="127.0.0.1", port=8199, access_log=False)
        finally:
            conn.rollback()
