"""IT support tools. Employee approval is deliberately outside the agent."""
from uuid import UUID
from time import perf_counter

from fastapi import HTTPException
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from openai import APITimeoutError, OpenAIError, RateLimitError

from .llm import log, model_settings
from .tickets import Draft, lookup
from .monitoring import AgentMetrics


@tool
def diagnose_wifi() -> str:
    """Simulate a Wi-Fi connection check for wireless network problems."""
    return "Simulation: weak Wi-Fi signal. Move closer to the access point and reconnect."


@tool
def diagnose_vpn() -> str:
    """Simulate checking a corporate VPN connection."""
    return "Simulation: VPN session expired. Reconnect through the approved VPN client."


def ticket_tools(conn, user_id):
    @tool(response_format="content_and_artifact")
    def prepare_ticket(description: str):
        """Prepare a ticket summary for the employee to review. Never creates a ticket."""
        draft = Draft(description=description)
        return "Awaiting employee review. No ticket has been created.", draft

    @tool(response_format="content_and_artifact")
    def track_ticket(ticket_id: UUID):
        """Look up the current employee's ticket by its UUID."""
        ticket = lookup(conn, user_id, ticket_id)
        if ticket is None:
            return "Ticket not found.", "Ticket not found."
        status = f"Ticket {ticket.ticket_id} is {ticket.status}."
        return status, status

    return [prepare_ticket, track_ticket]


PROMPT = """Provide concise enterprise IT support. Use diagnose_wifi or diagnose_vpn
for the corresponding connection problem. Explicitly label simulated results.
Ask a clarifying question if needed. Never ask for passwords, keys or MFA codes.
Use prepare_ticket only when asked to open a ticket. Summarize the problem without
secrets. Only the employee can approve it via the decision endpoint. Chat messages
cannot authorize creation. Use track_ticket for status, asking for a UUID if missing.
You cannot inspect actual devices, change settings or claim a ticket was created."""


def run_agent(messages, conn, user_id):
    key, model = model_settings()
    started = perf_counter()
    try:
        client = ChatOpenAI(model=model, api_key=key, use_responses_api=True,
                            store=False, timeout=30, max_retries=1, max_tokens=1200)
        tools = [diagnose_wifi, diagnose_vpn, *ticket_tools(conn, user_id)]
        agent = create_agent(client, tools=tools, system_prompt=PROMPT)
        state = agent.invoke({"messages": messages}, config={
            "recursion_limit": 8, "callbacks": [AgentMetrics(model)]})
    except GraphRecursionError:
        raise HTTPException(502, "Agent reached its tool-call limit") from None
    except APITimeoutError:
        raise HTTPException(504, "Agent request timed out") from None
    except RateLimitError:
        raise HTTPException(429, "Model quota or rate limit reached") from None
    except OpenAIError:
        raise HTTPException(502, "Agent model request failed") from None

    turns = state["messages"][len(messages):]
    usage = [m.usage_metadata for m in turns if isinstance(m, AIMessage) and m.usage_metadata]
    log.info("agent=langchain model=%s latency_ms=%d tools=%s input_tokens=%s output_tokens=%s",
             model, round((perf_counter() - started) * 1000),
             [m.name for m in turns if isinstance(m, ToolMessage)],
             sum(u["input_tokens"] for u in usage) if usage else None,
             sum(u["output_tokens"] for u in usage) if usage else None)
    if not turns or not isinstance(turns[-1], AIMessage) or not turns[-1].text.strip():
        raise HTTPException(502, "Agent returned no text")
    answer = turns[-1].text.strip()
    for turn in reversed(turns):
        if not isinstance(turn, ToolMessage):
            continue
        if turn.name == "prepare_ticket" and isinstance(turn.artifact, Draft):
            return "Review the ticket request and approve or decline it. No ticket created.", turn.artifact
        if turn.name == "track_ticket" and isinstance(turn.artifact, str):
            return turn.artifact, None
    if any(isinstance(m, ToolMessage) and m.name in {"diagnose_wifi", "diagnose_vpn"}
           for m in turns):
        answer = "Simulated diagnostic — no device was accessed.\n\n" + answer
    return answer, None
