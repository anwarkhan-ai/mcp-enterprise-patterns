"""Versioned tool registry for MCP servers.

Pattern: tools evolve. v1 of `salesforce.search_accounts` returns three
fields per record; v2 returns nine. Older clients still call v1, newer
ones call v2. The registry tracks both, attaches scope and observability
metadata to each, and lets the server route per-version.
"""

from .tool_registry import (
    ToolRegistry,
    ToolDescriptor,
    ToolNotFoundError,
    ToolVersionConflict,
)

__all__ = [
    "ToolRegistry",
    "ToolDescriptor",
    "ToolNotFoundError",
    "ToolVersionConflict",
]
