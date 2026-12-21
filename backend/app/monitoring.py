"""Chat telemetry. Keep user text and credentials out of all measurements."""
import json
import logging
import os
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from time import perf_counter, time
from uuid import uuid4

from dotenv import dotenv_values
from fastapi import APIRouter, Depends, HTTPException
from langchain_core.callbacks import BaseCallbackHandler
from langsmith import Client, tracing_context
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode

from .auth import current_session
from .database import psycopg
from .database import ROOT

router = APIRouter(tags=["Monitoring"])
STORE = ROOT / ".monitoring" / "requests.sqlite3"
log = logging.getLogger("uvicorn.error")
# Standard text USD per million tokens: input, cached read, cache write, output.
PRICES = {"gpt-6-luna": (0.10, 0.01, 0.125, 0.50)}


@dataclass
class Usage:
    model: str = ""
    route: str = ""
    calls: int = 0
    measured: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached: int = 0
    writes: int = 0
    tools: list = field(default_factory=list)

    def record(self, inputs, outputs, cached=0, writes=0):
        self.measured += 1
        self.input_tokens += inputs
        self.output_tokens += outputs
        self.cached += cached or 0
        self.writes += writes or 0

    def cost(self):
        if not self.calls:
            return 0.0
        if self.measured != self.calls or self.model not in PRICES:
            return None
        regular = self.input_tokens - self.cached - self.writes
        if regular < 0:
            return None
        counts = (regular, self.cached, self.writes, self.output_tokens)
        return sum(n * price for n, price in zip(counts, PRICES[self.model])) / 1_000_000


current = ContextVar("usage", default=None)


def begin_call(model):
    usage = current.get()
    if usage:
        usage.model = model
        usage.calls += 1
    return usage


def tool_finished(name, started):
    usage = current.get()
    if usage:
        usage.tools.append({"name": name, "ms": round((perf_counter()-started)*1000, 2)})


class AgentMetrics(BaseCallbackHandler):
    """Count every model turn including those before a failed tool loop."""
    run_inline = True

    def __init__(self, model):
        self.model = model
        self.usage = current.get()
        self.started = {}

    def on_chat_model_start(self, *args, **kwargs):
        if self.usage:
            self.usage.model = self.model
            self.usage.calls += 1

    def on_llm_end(self, response, **kwargs):
        if self.usage:
            msg = response.generations[0][0].message
            data = msg.usage_metadata
            if data:
                details = data.get("input_token_details") or {}
                self.usage.record(data["input_tokens"], data["output_tokens"],
                                  details.get("cache_read"), details.get("cache_creation"))

    def on_tool_start(self, serialized, *args, run_id, **kwargs):
        name = serialized.get("name")
        if name in {"diagnose_wifi", "diagnose_vpn", "prepare_ticket", "track_ticket"}:
            self.started[run_id] = (name, perf_counter())

    def on_tool_end(self, *args, run_id, **kwargs):
        if run_id in self.started and self.usage:
            name, start = self.started.pop(run_id)
            self.usage.tools.append({"name": name, "ms": round((perf_counter()-start)*1000, 2)})

    on_tool_error = on_tool_end


def settings():
    return {**dotenv_values(ROOT / ".env"), **os.environ}


@lru_cache(maxsize=1)
def providers():
    resource = Resource.create({"service.name": "enterprise-it-support"})
    traces = TracerProvider(resource=resource)
    readers = []
    endpoint = settings().get("SUPPORT_OTLP_ENDPOINT")
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        base = endpoint.rstrip("/")
        traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=base+"/v1/traces")))
        readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=base+"/v1/metrics")))
    meters = MeterProvider(resource=resource, metric_readers=readers)
    return traces.get_tracer("support"), meters.get_meter("support")


@lru_cache(maxsize=1)
def smith():
    config = settings()
    if config.get("SUPPORT_LANGSMITH_ENABLED", "").lower() == "true" and config.get("LANGSMITH_API_KEY"):
        return Client(api_key=config["LANGSMITH_API_KEY"], omit_traced_runtime_info=True)


@contextmanager
def database():
    STORE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(STORE, timeout=1)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS events (owner TEXT, created REAL, payload TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS recent ON events(owner,created DESC)")
        db.execute("DELETE FROM events WHERE created < ?", (time()-30*86400,))
        yield db


@router.get("/usage")
def recent(session=Depends(current_session)):
    """Your latest 100 authenticated chat requests from the last 30 days."""
    try:
        with database() as db:
            rows = db.execute("SELECT payload FROM events WHERE owner=? ORDER BY created DESC LIMIT 100",
                              (str(session[0]),)).fetchall()
            return [json.loads(row[0]) for row in rows]
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "Usage history is unavailable") from None


def export_otel(event, start):
    tracer, meter = providers()
    labels = {"mode": event["mode"], "status": event["status"]}
    span = tracer.start_span("support.chat", start_time=int(start.timestamp()*1e9))
    try:
        span.set_attributes({k: v for k, v in event.items() if v is not None and k != "tools"})
        span.set_status(StatusCode.ERROR if event["status"] >= 400 else StatusCode.OK)
        meter.create_counter("support.requests").add(1, labels)
        for name in ("input_tokens", "output_tokens", "estimated_usd"):
            if event[name] is not None:
                meter.create_counter("support."+name).add(event[name], labels)
        meter.create_histogram("support.duration", unit="ms").record(event["ms"], labels)
        for tool in event["tools"]:
            span.add_event("tool", tool)
            meter.create_histogram("support.tool.duration", unit="ms").record(
                tool["ms"], {"tool": tool["name"]})
    finally:
        span.end(end_time=int(start.timestamp()*1e9 + event["ms"]*1e6))


def export_smith(event, start):
    client = smith()
    if client:
        client.create_run(name="support.chat", run_type="chain", id=uuid4(),
                          project_name=settings().get("LANGSMITH_PROJECT") or "it-support",
                          inputs={"mode": event["mode"]}, outputs=event, start_time=start,
                          end_time=datetime.now(timezone.utc),
                          error="HTTP "+str(event["status"]) if event["status"] >= 400 else None)


def save(owner, event):
    with database() as db:
        db.execute("INSERT INTO events VALUES (?,?,?)", (str(owner), time(), json.dumps(event)))


@contextmanager
def monitor(owner, mode):
    start = datetime.now(timezone.utc)
    clock = perf_counter()
    usage = Usage()
    handle = current.set(usage)
    status = 500
    try:
        # Avoid automatic model tracing of prompts and replies.
        with tracing_context(enabled=False):
            yield
        status = 200
    except HTTPException as exc:
        status = exc.status_code
        raise
    except (RuntimeError, psycopg.Error):
        status = 503
        raise
    finally:
        current.reset(handle)
        complete = usage.measured == usage.calls
        event = dict(at=start.isoformat(), mode=mode, status=status,
                     ms=round((perf_counter()-clock)*1000, 2), route=usage.route,
                     model=usage.model, calls=usage.calls, tools=usage.tools,
                     input_tokens=usage.input_tokens if complete else None,
                     output_tokens=usage.output_tokens if complete else None,
                     estimated_usd=usage.cost())
        log.info("support.chat %s", json.dumps(event))
        for sink, args in ((save, (owner, event)), (export_otel, (event, start)),
                           (export_smith, (event, start))):
            try:
                sink(*args)
            except Exception:
                log.warning("Monitoring unavailable: %s", sink.__name__)
