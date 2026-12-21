"""OpenAI Responses gateway shared by the support API and future agents."""
import logging
import os
from time import perf_counter

from dotenv import dotenv_values
from fastapi import HTTPException
from openai import OpenAI, OpenAIError, APITimeoutError, RateLimitError

from .database import ROOT
from .monitoring import begin_call

log = logging.getLogger("uvicorn.error")
INSTRUCTIONS = (
    "You are an enterprise IT support assistant. Give short, safe troubleshooting "
    "steps and ask for missing context. Never request passwords, API keys or codes. "
    "You have no tools. Never claim to run diagnostics, change settings or open tickets."
)


def model_settings():
    config = dotenv_values(ROOT / ".env")
    key = os.getenv("OPENAI_API_KEY") or config.get("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL") or config.get("OPENAI_MODEL") or "gpt-6-luna"
    if not key or not key.strip():
        raise HTTPException(503, "Set OPENAI_API_KEY in backend/.env")
    return key.strip(), model


def generate(messages):
    key, model = model_settings()
    start = perf_counter()
    try:
        with OpenAI(api_key=key.strip(), timeout=30, max_retries=1) as client:
            metrics = begin_call(model)
            result = client.responses.create(
                model=model, instructions=INSTRUCTIONS, input=messages,
                store=False, max_output_tokens=1200,
            )
    except APITimeoutError:
        raise HTTPException(504, "Model request timed out") from None
    except RateLimitError:
        raise HTTPException(429, "Model quota or rate limit reached") from None
    except OpenAIError:
        raise HTTPException(502, "Model request failed. Check credentials and model access.") from None
    if metrics and result.usage:
        details = result.usage.input_tokens_details
        metrics.record(result.usage.input_tokens, result.usage.output_tokens,
                       getattr(details, "cached_tokens", 0), getattr(details, "cache_write_tokens", 0))
    if result.status != "completed" or not result.output_text.strip():
        raise HTTPException(502, "Model returned no complete text response")
    elapsed = round((perf_counter() - start) * 1000)
    usage = result.usage
    log.info("model=%s latency_ms=%d input_tokens=%s output_tokens=%s",
             model, elapsed, usage.input_tokens if usage else None,
             usage.output_tokens if usage else None)
    return result.output_text.strip()
