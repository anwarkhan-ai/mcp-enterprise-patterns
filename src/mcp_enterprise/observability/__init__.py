"""Observability patterns for MCP tool servers.

OpenTelemetry-first. Spans for each tool call, structured logs that link
to the active trace, and conventions for cost and latency metrics on
downstream LLM calls.

Modules:
    tracing: OpenTelemetry tracer setup and tool-call span helpers.
"""

from .tracing import setup_tracer, tool_span, ToolSpanAttributes

__all__ = ["setup_tracer", "tool_span", "ToolSpanAttributes"]
