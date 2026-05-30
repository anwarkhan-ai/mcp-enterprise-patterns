# Observability patterns

The MCP protocol is silent on observability. This document covers the conventions used by `mcp_enterprise.observability` to make production MCP servers observable.

## The standard span shape

Every tool invocation emits one OpenTelemetry span with this attribute set:

| Attribute | Type | Required | Meaning |
|-----------|------|----------|---------|
| `mcp.tool_name` | string | yes | Fully-qualified tool name (e.g. `salesforce.search_accounts`) |
| `mcp.tool_version` | string | yes | Registered version (e.g. `v1`, `v2`) |
| `mcp.tenant_id` | string | yes | Tenant identifier from the validated JWT |
| `mcp.outcome` | string | yes | `success`, or the exception class name on error |
| `mcp.latency_ms` | float | yes | End-to-end span duration |
| `mcp.input_tokens` | int | when applicable | Token count sent to a wrapped LLM |
| `mcp.output_tokens` | int | when applicable | Token count returned by a wrapped LLM |
| `mcp.result_count` | int | when applicable | Records returned (set by tool implementation) |

Standardising these makes cross-team dashboards and cost rollups tractable. Without this discipline, every team's spans look different and cross-tenant analytics become custom work each time.

## Why a context manager

The `tool_span` context manager wraps the invocation so you cannot forget:

- Setting the standard attributes (set before `yield`)
- Recording the outcome on success
- Recording the exception and `ERROR` status on failure
- Capturing the latency (done in `finally`)

```python
from mcp_enterprise.observability import tool_span, ToolSpanAttributes

attrs = ToolSpanAttributes(
    tool_name="salesforce.search_accounts",
    tenant_id=claims.tenant_id,
    tool_version="v2",
)

with tool_span(tracer, attrs) as span:
    result = await invoke_tool(args)
    span.set_attribute("mcp.result_count", len(result))
```

The exception path records the exception with `span.record_exception` and sets the status to `ERROR`. You do not have to remember to do this in every tool implementation.

## Exporting to your tracing backend

The `setup_tracer` helper defaults to `ConsoleSpanExporter` so the examples run with no infrastructure. In production, swap in an OTLP exporter:

```python
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)

tracer = setup_tracer(
    service_name="mcp-tool-server",
    exporter=OTLPSpanExporter(
        endpoint=os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"],
    ),
)
```

This routes spans to any OTLP-speaking collector — Datadog Agent, Honeycomb, Tempo, Jaeger, AWS X-Ray, or a self-hosted collector.

## Latency budgets

Each tool descriptor in the registry can declare a `latency_budget_ms`. Emit a metric or alert when the actual latency exceeds the budget. The simplest implementation:

```python
if descriptor.latency_budget_ms is not None:
    if span_latency_ms > descriptor.latency_budget_ms:
        logger.warning(
            "tool.latency_budget_exceeded",
            tool=descriptor.name,
            budget=descriptor.latency_budget_ms,
            actual=span_latency_ms,
        )
```

For a richer implementation, emit an OpenTelemetry metric so the budget violation rate is queryable in your metrics backend.

## Cost observability

For tools that wrap LLM calls, capture `mcp.input_tokens` and `mcp.output_tokens` on the span. A daily rollup query can then produce per-tenant cost:

```sql
SELECT
    tenant_id,
    tool_name,
    SUM(input_tokens)  AS total_input_tokens,
    SUM(output_tokens) AS total_output_tokens,
    SUM(input_tokens)  * $input_unit_price  AS input_cost,
    SUM(output_tokens) * $output_unit_price AS output_cost
FROM mcp_tool_spans
WHERE span_start_date = CURRENT_DATE
GROUP BY tenant_id, tool_name
ORDER BY input_cost + output_cost DESC
```

The exact storage depends on your tracing backend's query layer. The point is: capture tokens on the span at invocation time, and your cost dashboard is one query away.

## Linking logs to spans

Structured logs that include `trace_id` and `span_id` are searchable side-by-side with traces. The `structlog` configuration used in the example modules can be extended with an OpenTelemetry processor that injects the current trace context:

```python
import structlog
from opentelemetry import trace

def add_trace_context(logger, method_name, event_dict):
    span = trace.get_current_span()
    if span and span.get_span_context().is_valid:
        ctx = span.get_span_context()
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
        event_dict["span_id"] = format(ctx.span_id, "016x")
    return event_dict

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        add_trace_context,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
)
```

Now every log line carries the trace context, and a click in your tracing UI lands you on the matching log entries.

## What this pattern does not solve

- **Sampling strategy.** The default `BatchSpanProcessor` sends every span. At scale you will want tail sampling or head sampling with error-prioritisation. That is a deploy-time decision and lives outside this library.
- **Metrics.** This module covers tracing. For per-tool throughput, error rate, and latency histograms as first-class metrics, add an OpenTelemetry Meter and create instruments alongside the spans.
- **Logging backend.** Structured logs are emitted via `structlog`. Where they go (stdout to a Fluent Bit sidecar, direct to Datadog, etc.) is deployment-specific.

## See also

- `docs/authorization-patterns.md` for the auth layer that produces the `tenant_id`
- `src/mcp_enterprise/observability/tracing.py` for the implementation
- OpenTelemetry semantic conventions: [opentelemetry.io/docs/specs/semconv](https://opentelemetry.io/docs/specs/semconv/)
