"""LangChain IT support agent with read-only simulated diagnostics."""
from time import perf_counter

from fastapi import HTTPException
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from openai import APITimeoutError, OpenAIError, RateLimitError

from .llm import log, model_settings


@tool
def diagnose_wifi() -> str:
    """Simulate a Wi-Fi connection check for wireless network problems."""
    return "Simulation: weak Wi-Fi signal. Move closer to the access point and reconnect."


@tool
def diagnose_vpn() -> str:
    """Simulate checking a corporate VPN connection."""
    return "Simulation: VPN session expired. Reconnect through the approved VPN client."


PROMPT = """Provide concise enterprise IT support. Use diagnose_wifi or diagnose_vpn
for the corresponding connection problem. Explicitly label simulated results.
Ask a clarifying question if needed. Never ask for passwords, keys or MFA codes.
You cannot inspect actual devices, change settings or create tickets. Do not
claim to perform those actions. Offer safe troubleshooting steps."""


def run_agent(messages):
    key, model = model_settings()
    started = perf_counter()
    try:
        client = ChatOpenAI(model=model, api_key=key, use_responses_api=True,
                            store=False, timeout=30, max_retries=1, max_tokens=1200)
        agent = create_agent(client, tools=[diagnose_wifi, diagnose_vpn], system_prompt=PROMPT)
        state = agent.invoke({"messages": messages}, config={"recursion_limit": 8})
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
    if any(isinstance(m, ToolMessage) for m in turns):
        return "Simulated diagnostic — no device was accessed.\n\n" + answer
    return answer
