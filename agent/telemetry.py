"""Bounded labels only. Never attach credentials, raw prompts, tool payloads or session IDs."""
import os
from contextlib import contextmanager
from time import perf_counter

from opentelemetry import trace
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from prometheus_client import Counter, Histogram

TURNS=Histogram("maintenance_agent_turn_seconds","Time to finish a turn",["action","outcome"],
                buckets=(.1,.5,1,2,4,8,15,30,55,75))
TOOLS=Histogram("maintenance_agent_tool_seconds","Time per MCP attempt",["tool","outcome"])
USAGE=Counter("maintenance_agent_tokens_total","Reported model tokens")
RETRIEVAL=Histogram("maintenance_retrieval_seconds","Retrieval time",["path"])
TRACER=trace.get_tracer("maintenance.agent")


def configure():
    endpoint=os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    if not endpoint:
        return
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    provider=TracerProvider(resource=Resource.create({"service.name":"maintenance-agent"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint,timeout=3)))
    trace.set_tracer_provider(provider)


def turn_span(action,parent):
    ctx=TraceContextTextMapPropagator().extract({"traceparent":parent or ""})
    return TRACER.start_as_current_span("agent."+action, context=ctx,kind=trace.SpanKind.SERVER,
                                        record_exception=False,set_status_on_exception=False)


@contextmanager
def tool_span(name):
    start=perf_counter()
    outcome="error"
    with TRACER.start_as_current_span("mcp."+name,kind=trace.SpanKind.CLIENT,
                                     record_exception=False,set_status_on_exception=False):
        try:
            yield
            outcome="ok"
        finally:
            TOOLS.labels(name,outcome).observe(perf_counter()-start)
