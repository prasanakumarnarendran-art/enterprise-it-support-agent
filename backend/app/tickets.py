"""Ticket workflow: preview, employee decision, then owner-only tracking."""
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .auth import current_session, database

router = APIRouter(prefix="/tickets", tags=["Tickets"])


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    description: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00]+$")
    chat_id: UUID | None = None


class Preview(Draft):
    request_id: UUID
    expires_at: datetime


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "decline"]


class Ticket(BaseModel):
    ticket_id: UUID
    chat_id: UUID
    description: str
    status: str
    approved_at: datetime
    created_at: datetime


# Matches the local server's single-process session lifetime.
pending: dict[UUID, tuple[UUID, Preview]] = {}
lock = Lock()


def preview(user_id, draft):
    now = datetime.now(timezone.utc)
    item = Preview(**draft.model_dump(), request_id=uuid4(),
                   expires_at=now + timedelta(minutes=15))
    with lock:
        for key in [k for k, (_, p) in pending.items() if p.expires_at <= now]:
            del pending[key]
        if sum(owner == user_id for owner, _ in pending.values()) >= 20:
            raise HTTPException(429, "Too many pending ticket requests")
        pending[item.request_id] = (user_id, item)
    return item


def require_chat(conn, user_id, chat_id):
    if chat_id and not conn.execute(
        "SELECT 1 FROM chats WHERE user_id=%s AND id=%s", (user_id, chat_id)
    ).fetchone():
        raise HTTPException(404, "Chat not found")


@router.post("/requests", status_code=201)
def request_ticket(draft: Draft, session=Depends(current_session), conn=Depends(database)) -> Preview:
    """Preview a request. This does not create a ticket."""
    require_chat(conn, session[0], draft.chat_id)
    return preview(session[0], draft)


def lookup(conn, user_id, ticket_id):
    row = conn.execute(
        """SELECT id,chat_id,description,status,approved_at,created_at
           FROM tickets WHERE user_id=%s AND id=%s""", (user_id, ticket_id)
    ).fetchone()
    if row:
        return Ticket(**dict(zip(Ticket.model_fields, row)))


@router.post("/requests/{request_id}/decision")
def decide(request_id: UUID, data: Decision, session=Depends(current_session),
           conn=Depends(database)) -> Ticket | Literal["declined"]:
    """Only the employee can approve the exact description shown in the preview."""
    user_id = session[0]
    # Claim once before writing so concurrent approvals cannot create duplicates.
    with lock:
        entry = pending.get(request_id)
        if not entry or entry[0] != user_id:
            raise HTTPException(404, "Request not found")
        _, draft = pending.pop(request_id)
    if draft.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(410, "Request expired")
    if data.decision == "decline":
        return "declined"

    require_chat(conn, user_id, draft.chat_id)
    chat_id = draft.chat_id
    if not chat_id:
        chat_id = conn.execute(
            "INSERT INTO chats(user_id,title) VALUES (%s,'Support ticket') RETURNING id",
            (user_id,),
        ).fetchone()[0]
    conn.execute(
        """INSERT INTO tickets(id,user_id,chat_id,description,approved_at)
           VALUES (%s,%s,%s,%s,now())""",
        (request_id, user_id, chat_id, draft.description),
    )
    ticket = lookup(conn, user_id, request_id)
    conn.commit()
    return ticket


@router.get("")
def list_tickets(session=Depends(current_session), conn=Depends(database),
                 limit: int = Query(20, ge=1, le=100),
                 offset: int = Query(0, ge=0)) -> list[Ticket]:
    """List the signed-in employee's tickets, most recent first."""
    rows = conn.execute(
        """SELECT id,chat_id,description,status,approved_at,created_at
           FROM tickets WHERE user_id=%s ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s""",
        (session[0], limit, offset),
    ).fetchall()
    return [Ticket(**dict(zip(Ticket.model_fields, row))) for row in rows]


@router.get("/{ticket_id}")
def track(ticket_id: UUID, session=Depends(current_session), conn=Depends(database)) -> Ticket:
    """Return a ticket belonging to the signed-in employee."""
    ticket = lookup(conn, session[0], ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket not found")
    return ticket
