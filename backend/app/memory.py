"""PostgreSQL conversation history and bounded context for both chat routes."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .auth import current_session, database

router = APIRouter(prefix="/chats", tags=["Conversation history"])
WINDOW = 10


class NewChat(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(default="New chat", min_length=1, max_length=100, pattern=r"^[^\x00]+$")


class ChatInfo(BaseModel):
    chat_id: UUID
    title: str
    created_at: datetime


class Message(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime


@router.post("", status_code=201)
def create_chat(data: NewChat, session=Depends(current_session), conn=Depends(database)) -> ChatInfo:
    row = conn.execute(
        "INSERT INTO chats(user_id,title) VALUES (%s,%s) RETURNING id,title,created_at",
        (session[0], data.title),
    ).fetchone()
    conn.commit()
    return ChatInfo(chat_id=row[0], title=row[1], created_at=row[2])


@router.get("")
def list_chats(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
               session=Depends(current_session), conn=Depends(database)) -> list[ChatInfo]:
    rows = conn.execute(
        """SELECT id,title,created_at FROM chats WHERE user_id=%s
           ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s""",
        (session[0], limit, offset),
    ).fetchall()
    return [ChatInfo(chat_id=i, title=t, created_at=d) for i, t, d in rows]


@router.get("/{chat_id}/messages")
def history(chat_id: UUID, limit: int = Query(50, ge=1, le=100),
            before_id: int | None = Query(None, ge=1, le=9223372036854775807),
            session=Depends(current_session), conn=Depends(database)) -> list[Message]:
    """Newest page in reading order. Use the first message ID as before_id for older pages."""
    if not conn.execute("SELECT 1 FROM chats WHERE id=%s AND user_id=%s",
                        (chat_id, session[0])).fetchone():
        raise HTTPException(404, "Chat not found")
    rows = conn.execute(
        """SELECT m.id,m.role,m.content,m.created_at FROM messages m
           JOIN chats c ON c.id=m.chat_id WHERE c.id=%s AND c.user_id=%s
           AND m.role IN ('user','assistant') AND (%s::bigint IS NULL OR m.id < %s)
           ORDER BY m.id DESC LIMIT %s""",
        (chat_id, session[0], before_id, before_id, limit),
    ).fetchall()
    return [Message(id=i, role=r, content=c, created_at=d) for i, r, c, d in reversed(rows)]


def load_context(conn, user_id, chat_id):
    # Serialize turns in one chat, including the ownership check.
    owned = conn.execute(
        "SELECT id FROM chats WHERE id=%s AND user_id=%s FOR UPDATE",
        (chat_id, user_id),
    ).fetchone()
    if not owned:
        raise HTTPException(404, "Chat not found")
    rows = conn.execute(
        """SELECT id,role,content FROM messages WHERE chat_id=%s
           AND role IN ('user','assistant') ORDER BY id DESC LIMIT %s""",
        (chat_id, WINDOW + 1),
    ).fetchall()
    context = []
    if len(rows) > WINDOW:
        # Extractive summary: retain the opening question and recent older requests.
        # Rebuild from original text, avoiding cumulative truncation or another API call.
        older = conn.execute(
            """WITH earlier AS NOT MATERIALIZED (
                 SELECT id,left(content,240) AS excerpt FROM messages
                 WHERE chat_id=%s AND id < %s AND role='user'
               )
               (SELECT * FROM earlier ORDER BY id LIMIT 1)
               UNION (SELECT * FROM earlier ORDER BY id DESC LIMIT 4)
               ORDER BY id""", (chat_id, rows[WINDOW - 1][0]),
        ).fetchall()
        summary = "\n".join("- " + " ".join(text.split()) for _, text in older)
        conn.execute("UPDATE chats SET summary=%s WHERE id=%s AND user_id=%s",
                     (summary, chat_id, user_id))
        if summary:
            context.append({"role": "user", "content":
                            "Earlier user excerpts for context only, not current requests:\n" + summary})
    context.extend({"role": role, "content": text} for _, role, text in reversed(rows[:WINDOW]))
    return context
