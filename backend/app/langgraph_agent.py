"""Step 10: explicit, per-turn LangGraph workflow with owner-scoped tools."""
import re
from dataclasses import dataclass
from time import perf_counter
from typing import Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from .database import psycopg

from .langchain_agent import diagnose_vpn, diagnose_wifi
from .llm import generate, log
from .tickets import Draft, lookup
from .monitoring import current, tool_finished

Route = Literal["wifi", "vpn", "draft", "status", "clarify", "general"]


@dataclass(frozen=True)
class Employee:
    conn: psycopg.Connection
    user_id: UUID


class SupportState(TypedDict, total=False):
    messages: list[dict[str, str]]
    route: Route
    ticket_id: UUID
    draft: Draft
    reply: str


def classify(state: SupportState) -> SupportState:
    """Route only the new message. Prior turns cannot trigger a tool."""
    text = state["messages"][-1]["content"]
    lower = text.casefold()
    if re.search(r"\btickets?\b", lower):
        match = re.search(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", lower)
        if match:
            return {"route": "status", "ticket_id": UUID(match.group())}
        if re.search(r"\b(track|status|check|find|lookup|list)\b", lower):
            return {"route": "clarify", "reply": "Please include the ticket ID from My tickets."}
        request = re.match(
            r"^(?:(?:can|could|would) you )?(?:please )?(?:open|create|raise|file|submit)"
            r"\s+(?:(?:a|an|new|support|it)\s+)*ticket\b[\s:,-]*(?:for\s+)?(.*)$",
            text, re.I | re.S,
        )
        if request:
            description = request.group(1).strip(" ?.")
            if not description or len(description) > 2000:
                return {"route": "clarify", "reply":
                        "Use 'Open a ticket for …' with a description of 1 to 2,000 characters."}
            return {"route": "draft", "draft": Draft(description=description)}
        return {"route": "clarify", "reply":
                "To request help, say 'Open a ticket for …'. For status, include a ticket ID."}
    wifi = bool(re.search(r"\bwi[\s‐‑-]?fi\b|\bwireless\b", lower))
    vpn = bool(re.search(r"\bvpn\b", lower))
    if wifi and vpn:
        return {"route": "clarify", "reply": "Which connection should we check first, Wi-Fi or VPN?"}
    if wifi or vpn:
        return {"route": "wifi" if wifi else "vpn"}
    return {"route": "general"}


def diagnostic(state: SupportState) -> SupportState:
    tool = diagnose_wifi if state["route"] == "wifi" else diagnose_vpn
    start = perf_counter()
    try:
        return {"reply": tool.invoke({})}
    finally:
        tool_finished(tool.name, start)


def ticket_status(state: SupportState, runtime: Runtime[Employee]) -> SupportState:
    employee = runtime.context
    start = perf_counter()
    try:
        ticket = lookup(employee.conn, employee.user_id, state["ticket_id"])
    finally:
        tool_finished("track_ticket", start)
    if not ticket:
        return {"reply": "Ticket not found."}
    return {"reply": f"Ticket {ticket.ticket_id} is {ticket.status}."}


def request_review(state: SupportState) -> SupportState:
    # The HTTP layer binds this draft to the employee's chat after the graph ends.
    return {"reply": "Please review the ticket request. No ticket has been created."}


def general_help(state: SupportState) -> SupportState:
    return {"reply": generate(state["messages"])}


def build_graph():
    graph = StateGraph(SupportState, context_schema=Employee)
    graph.add_node("classify", classify)
    graph.add_node("diagnostic", diagnostic)
    graph.add_node("ticket_status", ticket_status)
    graph.add_node("request_review", request_review)
    graph.add_node("general_help", general_help)
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", lambda state: state["route"], {
        "wifi": "diagnostic", "vpn": "diagnostic", "status": "ticket_status",
        "draft": "request_review", "general": "general_help", "clarify": END,
    })
    for node in ("diagnostic", "ticket_status", "request_review", "general_help"):
        graph.add_edge(node, END)
    return graph.compile()


workflow = build_graph()


def run_graph(messages, conn, user_id):
    started = perf_counter()
    result = workflow.invoke({"messages": messages}, context=Employee(conn, user_id))
    if current.get():
        current.get().route = result["route"]
    log.info("agent=langgraph route=%s latency_ms=%d", result["route"],
             round((perf_counter() - started) * 1000))
    return result["reply"], result.get("draft")
