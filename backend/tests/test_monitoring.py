from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import auth, monitoring as m
from app.main import app


@pytest.mark.anyio
async def test_owner_scoped_metrics_and_exports(monkeypatch):
    owner = uuid4()
    spans = InMemorySpanExporter()
    traces = TracerProvider()
    traces.add_span_processor(SimpleSpanProcessor(spans))
    reader = InMemoryMetricReader()
    metrics = MeterProvider(metric_readers=[reader])
    monkeypatch.setattr(m, "providers", lambda: (
        traces.get_tracer("test"), metrics.get_meter("test")))
    client = Mock()
    monkeypatch.setattr(m, "smith", lambda: client)
    with m.monitor(owner, "direct"):
        usage = m.begin_call("gpt-6-luna")
        usage.record(1000, 100, 200, 100)
    [span] = spans.get_finished_spans()
    assert span.attributes["input_tokens"] == 1000
    assert span.attributes["estimated_usd"] == pytest.approx(0.0001345)
    assert reader.get_metrics_data().resource_metrics
    client.create_run.assert_called_once()
    assert str(owner) not in str(client.create_run.call_args)
    assert str(owner) not in str(span.attributes)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test") as http:
            assert (await http.get("/usage")).status_code == 401
            app.dependency_overrides[auth.current_session] = lambda: (owner, "one")
            [event] = (await http.get("/usage")).json()
            assert event["output_tokens"] == 100
            app.dependency_overrides[auth.current_session] = lambda: (uuid4(), "two")
            assert (await http.get("/usage")).json() == []
    finally:
        app.dependency_overrides.clear()
        metrics.shutdown()
        traces.shutdown()


def test_no_usage_is_not_free_and_errors_stay_private(monkeypatch):
    owner = uuid4()
    assert m.Usage().cost() == 0
    assert m.Usage(model="unknown", calls=1, measured=1).cost() is None
    client = Mock()
    client.create_run.side_effect = OSError("offline")
    monkeypatch.setattr(m, "smith", lambda: client)
    with pytest.raises(m.HTTPException):
        with m.monitor(owner, "langchain"):
            m.begin_call("gpt-6-luna")
            raise m.HTTPException(502, "private error text")
    [row] = m.recent((owner, "one"))
    assert row["status"] == 502
    assert row["estimated_usd"] is None and row["input_tokens"] is None
    assert "private error text" not in str(row)
    assert "private error text" not in str(client.create_run.call_args)
