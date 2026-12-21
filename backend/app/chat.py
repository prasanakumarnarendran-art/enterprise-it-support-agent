from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .auth import current_session, database
from .llm import generate
from .langchain_agent import run_agent
from .langgraph_agent import run_graph
from .tickets import Preview, preview
from .memory import load_context
from .monitoring import monitor

router = APIRouter(tags=["IT support"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True,
                              json_schema_extra={"example": {"message": "My Wi-Fi keeps dropping."}})
    message: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")
    chat_id: UUID | None = None


class ChatReply(BaseModel):
    chat_id: UUID
    reply: str
    ticket_request: Preview | None = None


@router.post("/chat", response_model_exclude_none=True)
def chat(data: ChatRequest, session=Depends(current_session), conn=Depends(database)) -> ChatReply:
    """Omit chat_id to start a conversation. Send the returned ID to continue it."""
    return conversation(data, session, conn)


@router.post("/agent/chat", response_model_exclude_none=True)
def agent_chat(data: ChatRequest, session=Depends(current_session), conn=Depends(database)) -> ChatReply:
    """Ask the LangChain agent for IT help. Wi-Fi and VPN diagnostics are simulated."""
    return conversation(data, session, conn, run_agent)


@router.post("/langgraph/chat", response_model_exclude_none=True)
def graph_chat(data: ChatRequest, session=Depends(current_session), conn=Depends(database)) -> ChatReply:
    """Route a support request through the custom graph. Diagnostics are simulated."""
    return conversation(data, session, conn, run_graph)


def conversation(data, session, conn, agent=None):
    mode = "direct" if agent is None else "langgraph" if agent is run_graph else "langchain"
    with monitor(session[0], mode):
        return handle_turn(data, session, conn, agent)


def handle_turn(data, session, conn, agent):
    user_id = session[0]
    chat_id = data.chat_id
    history = load_context(conn, user_id, chat_id) if chat_id else []
    messages = history + [{"role": "user", "content": data.message}]
    reply, draft = agent(messages, conn, user_id) if agent else (generate(messages), None)
    if not chat_id:
        chat_id = conn.execute(
            "INSERT INTO chats(user_id,title) VALUES (%s,%s) RETURNING id",
            (user_id, " ".join(data.message.split())[:70]),
        ).fetchone()[0]
    conn.execute(
        """INSERT INTO messages(chat_id,role,content)
           VALUES (%s,'user',%s),(%s,'assistant',%s)""",
        (chat_id, data.message, chat_id, reply),
    )
    request = None
    if draft:
        request = preview(user_id, draft.model_copy(update={"chat_id": chat_id}))
    conn.commit()
    return ChatReply(chat_id=chat_id, reply=reply, ticket_request=request)
