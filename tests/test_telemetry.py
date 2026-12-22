from uuid import uuid4

import httpx
import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from agent import main, telemetry, workflow
from agent.tools import propagate


@pytest.mark.asyncio
async def test_error_cannot_be_hidden_by_partial_result(monkeypatch):
    provider = TracerProvider()
    spans = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(spans))
    monkeypatch.setattr(telemetry, "TRACER", provider.get_tracer("test"))
    monkeypatch.setenv("AGENT_SECRET", "unit")
    monkeypatch.setenv("MONITOR_TOKEN", "monitor")
    request_id = uuid4()
    parent = f"00-{request_id.hex}-aaaaaaaaaaaaaaaa-01"

    async def events(*args):
        with telemetry.tool_span("get_device_info"):
            request = httpx.Request("GET", "http://unit/mcp")
            await propagate(request)
            assert request.headers["traceparent"].split("-")[1] == request_id.hex
        yield {"stage":"error","message":"budget"}
        yield {"stage":"result","results":{}}

    monkeypatch.setattr(workflow,"execute",events)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url="http://unit") as client:
        assert (await client.get("/metrics")).status_code == 403
        response = await client.post("/stream",headers={"x-request-id":str(request_id),"traceparent":parent,
            "x-grant":"dummy","x-actor":"1","x-agent-secret":"unit"},
            json=dict(session_id=str(uuid4()),device=4,action="ask",message="private-text"))
        assert "budget" in response.text
        metrics = await client.get("/metrics",headers={"Authorization":"Bearer monitor"})
        assert metrics.status_code == 200 and "maintenance_agent_turn_seconds_count" in metrics.text
        assert "private-text" not in metrics.text
    child, server = spans.get_finished_spans()
    assert child.parent.span_id == server.context.span_id
    assert server.context.trace_id == request_id.int
    assert server.status.status_code == StatusCode.ERROR
    assert "private-text" not in server.to_json()
    provider.shutdown()
