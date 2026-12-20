from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .auth import current_session, database
from .llm import generate
from .langchain_agent import run_agent

router = APIRouter(tags=["IT support"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True,
                              json_schema_extra={"example": {"message": "My Wi-Fi keeps dropping."}})
    message: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")
    chat_id: UUID | None = None


class ChatReply(BaseModel):
    chat_id: UUID
    reply: str


@router.post("/chat")
def chat(data: ChatRequest, session=Depends(current_session), conn=Depends(database)) -> ChatReply:
    """Omit chat_id to start a conversation. Send the returned ID to continue it."""
    return conversation(data, session, conn, generate)


@router.post("/agent/chat")
def agent_chat(data: ChatRequest, session=Depends(current_session), conn=Depends(database)) -> ChatReply:
    """Ask the LangChain agent for IT help. Wi-Fi and VPN diagnostics are simulated."""
    return conversation(data, session, conn, run_agent)


def conversation(data, session, conn, respond):
    user_id = session[0]
    chat_id = data.chat_id
    history = []
    if chat_id:
        owned = conn.execute(
            "SELECT id FROM chats WHERE id=%s AND user_id=%s FOR UPDATE",
            (chat_id, user_id),
        ).fetchone()
        if not owned:
            raise HTTPException(404, "Chat not found")
        rows = conn.execute(
            """SELECT role,content FROM messages WHERE chat_id=%s
               AND role IN ('user','assistant') ORDER BY id DESC LIMIT 10""",
            (chat_id,),
        ).fetchall()
        history = [{"role": role, "content": content} for role, content in reversed(rows)]
    reply = respond(history + [{"role": "user", "content": data.message}])
    if not chat_id:
        chat_id = conn.execute(
            "INSERT INTO chats(user_id) VALUES (%s) RETURNING id", (user_id,)
        ).fetchone()[0]
    conn.execute(
        """INSERT INTO messages(chat_id,role,content)
           VALUES (%s,'user',%s),(%s,'assistant',%s)""",
        (chat_id, data.message, chat_id, reply),
    )
    conn.commit()
    return ChatReply(chat_id=chat_id, reply=reply)
