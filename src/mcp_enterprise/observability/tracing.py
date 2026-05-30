"""OpenTelemetry tracing for MCP tool calls.

Pattern: every tool invocation gets its own span with a stable set of
attributes that production dashboards depend on:

- `mcp.tool_name`: which tool was called
- `mcp.tenant_id`: which tenant initiated the call
- `mcp.tool_version`: tool registry version
- `mcp.outcome`: success | scope_denied | tool_error | timeout
- `mcp.latency_ms`: end-to-end latency
- `mcp.input_tokens` / `mcp.output_tokens`: when the tool wraps an LLM call

Standardising these attributes makes it possible to build cross-tenant
dashboards, per-tool latency budgets, and cost-attribution rollups
without per-team instrumentation work.
"""

from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass, field
from typing import Iterator, Optional

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
)
from opentelemetry.trace import Span, Status, StatusCode

TRACER_NAME = "mcp.enterprise"


@dataclass
class ToolSpanAttributes:
    """Attributes attached to every MCP tool-call span."""

    tool_name: str
    tenant_id: str
    tool_version: str = "unknown"
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    extras: dict[str, str] = field(default_factory=dict)


def setup_tracer(
    service_name: str = "mcp-tool-server",
    *,
    exporter=None,  # type: ignore[no-untyped-def]
) -> trace.Tracer:
    """Configure a TracerProvider and return a tracer for the service.

    By default exports to console. In production swap in an OTLP exporter
    pointed at a Datadog Agent, Honeycomb, Tempo, or any OTLP collector.
    """
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(exporter or ConsoleSpanExporter())
    )
    trace.set_tracer_provider(provider)
    return trace.get_tracer(TRACER_NAME)


@contextlib.contextmanager
def tool_span(
    tracer: trace.Tracer,
    attributes: ToolSpanAttributes,
) -> Iterator[Span]:
    """Context manager that opens a span around a tool invocation.

    Records latency, outcome, and standard MCP attributes. On exception
    the span is marked as ERROR and re-raises.

    Example:
        attrs = ToolSpanAttributes(
            tool_name="salesforce.search_accounts",
            tenant_id=claims.tenant_id,
            tool_version="v2",
        )
        with tool_span(tracer, attrs) as span:
            result = await invoke_tool(...)
            span.set_attribute("mcp.result_count", len(result))
    """
    span_name = f"mcp.tool.{attributes.tool_name}"
    start = time.perf_counter()

    with tracer.start_as_current_span(span_name) as span:
        span.set_attribute("mcp.tool_name", attributes.tool_name)
        span.set_attribute("mcp.tenant_id", attributes.tenant_id)
        span.set_attribute("mcp.tool_version", attributes.tool_version)
        if attributes.input_tokens is not None:
            span.set_attribute("mcp.input_tokens", attributes.input_tokens)
        if attributes.output_tokens is not None:
            span.set_attribute("mcp.output_tokens", attributes.output_tokens)
        for key, value in attributes.extras.items():
            span.set_attribute(f"mcp.{key}", value)

        try:
            yield span
            span.set_attribute("mcp.outcome", "success")
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            outcome = type(exc).__name__
            span.set_attribute("mcp.outcome", outcome)
            span.set_status(Status(StatusCode.ERROR, description=str(exc)))
            span.record_exception(exc)
            raise
        finally:
            latency_ms = (time.perf_counter() - start) * 1000
            span.set_attribute("mcp.latency_ms", round(latency_ms, 3))
