import os
from pathlib import Path

# The pure Python driver needs the installed PostgreSQL client library.
pg_bin = Path(r"C:\Program Files\PostgreSQL\18\bin")
if os.name == "nt" and (pg_bin / "libpq.dll").exists():
    os.environ["PATH"] = str(pg_bin) + os.pathsep + os.environ["PATH"]

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
LOCAL = dict(host=os.getenv("IT_DB_HOST", "127.0.0.1"),
             port=int(os.getenv("IT_DB_PORT", "5432")), connect_timeout=3)
DB = "enterprise_it_support"
ROLE = "it_support_app"


def connect():
    secret = os.getenv("IT_DB_PASSWORD_FILE")
    password = (Path(secret).read_text(encoding="utf-8").strip() if secret else
                os.getenv("IT_DB_PASSWORD") or dotenv_values(ROOT / ".env").get("IT_DB_PASSWORD"))
    if not password:
        raise RuntimeError("Run backend/setup_db.py first")
    return psycopg.connect(**LOCAL, dbname=DB, user=ROLE, password=password)


def check_database():
    with connect() as conn:
        for table in ("users", "chats", "messages", "tickets"):
            conn.execute(psycopg.sql.SQL("SELECT 1 FROM {} LIMIT 0").format(
                psycopg.sql.Identifier(table)
            ))
