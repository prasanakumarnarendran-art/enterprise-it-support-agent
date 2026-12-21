"""Persistent LangGraph approval boundary shared by all ticket entry points."""
from contextlib import contextmanager
from threading import Lock
from time import time
from typing import TypedDict

from fastapi import HTTPException
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .database import ROOT

STORE = ROOT / ".checkpoints" / "approvals.sqlite3"
lock = Lock()


class Review(TypedDict, total=False):
    preview: dict
    decision: str


def ask_employee(state: Review):
    # This node runs again on resume. No side effects before the interrupt.
    choice = interrupt(state["preview"])
    if choice not in ("approve", "decline"):
        raise ValueError("Invalid review decision")
    return {"decision": choice}


def compile_review(saver):
    graph = StateGraph(Review)
    graph.add_node("employee_review", ask_employee)
    graph.add_edge(START, "employee_review")
    graph.add_edge("employee_review", END)
    return graph.compile(checkpointer=saver)


def config(thread):
    return {"configurable": {"thread_id": thread}}


def remove(saver, thread):
    saver.delete_thread(thread)
    with saver.conn:
        saver.conn.execute("DELETE FROM reviews WHERE thread=?", (thread,))


@contextmanager
def storage():
    # The local app has one worker. Serialize competing decisions in that worker.
    STORE.parent.mkdir(exist_ok=True, parents=True)
    with lock, SqliteSaver.from_conn_string(str(STORE)) as saver:
        saver.setup()
        saver.conn.execute("""CREATE TABLE IF NOT EXISTS reviews(
            thread TEXT PRIMARY KEY, owner TEXT NOT NULL, expires REAL NOT NULL)""")
        yield saver, compile_review(saver)


def active(saver, owner):
    expired = saver.conn.execute("SELECT thread FROM reviews WHERE expires<=?", (time(),)).fetchall()
    for (thread,) in expired:
        remove(saver, thread)
    return saver.conn.execute(
        "SELECT thread FROM reviews WHERE owner=? ORDER BY expires DESC", (str(owner),)
    ).fetchall()


def pause(owner, item):
    thread = str(item.request_id)
    with storage() as (saver, graph):
        if len(active(saver, owner)) >= 20:
            raise HTTPException(429, "Too many pending ticket requests")
        with saver.conn:
            saver.conn.execute("INSERT INTO reviews VALUES (?,?,?)",
                               (thread, str(owner), item.expires_at.timestamp()))
        try:
            result = graph.invoke({"preview": item.model_dump(mode="json")}, config(thread))
            if not result.get("__interrupt__"):
                raise HTTPException(503, "Could not pause for review")
        except Exception:
            remove(saver, thread)
            raise


def pending(owner):
    with storage() as (saver, graph):
        items = []
        for (thread,) in active(saver, owner):
            state = graph.get_state(config(thread))
            if state.values.get("preview") and state.values.get("decision") != "decline":
                items.append(state.values["preview"])
        return items


@contextmanager
def resume(owner, request_id, decision):
    thread = str(request_id)
    with storage() as (saver, graph):
        row = saver.conn.execute("SELECT expires FROM reviews WHERE thread=? AND owner=?",
                                 (thread, str(owner))).fetchone()
        if not row:
            raise HTTPException(404, "Request not found")
        if row[0] <= time():
            remove(saver, thread)
            raise HTTPException(410, "Request expired")
        cfg = config(thread)
        state = graph.get_state(cfg)
        if state.interrupts:
            result = graph.invoke(Command(resume=decision), cfg)
        else:
            # Retry only the same decision after an interrupted PostgreSQL commit.
            result = state.values
        if result.get("decision") != decision or result.get("__interrupt__"):
            raise HTTPException(409, "Review already decided or unavailable")
        yield result["preview"]
        # Keep the checkpoint on failure so the owner can retry.
        remove(saver, thread)
