"""Run from a local interactive terminal. Never store the administrator password."""
import getpass
import secrets

from app.database import DB, LOCAL, ROLE, ROOT, check_database
import psycopg
from dotenv import dotenv_values, set_key
from psycopg import sql



def setup(admin=None):
    env = ROOT / ".env"
    if dotenv_values(env).get("IT_DB_PASSWORD"):
        check_database()
        return
    if admin is None:
        admin = getpass.getpass("Local PostgreSQL password for postgres (typing is hidden): ")
    if not admin:
        raise ValueError("No password entered")
    password = secrets.token_urlsafe(36)
    with psycopg.connect(**LOCAL, dbname="postgres", user="postgres",
                         password=admin, autocommit=True) as server:
        if server.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,)).fetchone():
            raise ValueError("Database already exists. No changes made.")
        if server.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (ROLE,)).fetchone():
            raise ValueError("Role already exists. No changes made.")
        server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB)))
    with psycopg.connect(**LOCAL, dbname=DB, user="postgres", password=admin) as conn:
        conn.execute((ROOT / "schema.sql").read_text())
        conn.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
            sql.Identifier(ROLE), sql.Literal(password)))
        conn.execute("REVOKE CONNECT ON DATABASE enterprise_it_support FROM PUBLIC")
        conn.execute("GRANT CONNECT ON DATABASE enterprise_it_support TO it_support_app")
        conn.execute("GRANT USAGE ON SCHEMA public TO it_support_app")
        conn.execute("GRANT SELECT, INSERT, UPDATE ON users, chats, messages, tickets TO it_support_app")
        conn.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO it_support_app")
    set_key(str(env), "IT_DB_PASSWORD", password)
    check_database()


if __name__ == "__main__":
    try:
        setup()
        print("Database ready. All four tables verified.")
    except psycopg.OperationalError:
        print("Could not connect. Check the server and password.")
        raise SystemExit(1)
    except ValueError as error:
        print(error)
        raise SystemExit(1)
