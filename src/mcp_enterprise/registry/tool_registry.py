"""Versioned in-memory tool registry.

Each tool is registered with a name, a version (semver-style string),
a required scope, an optional latency budget, and the callable that
implements the tool. Resolution rules:

- `resolve("salesforce.search_accounts")` returns the latest version.
- `resolve("salesforce.search_accounts", version="v1")` returns that
  specific version, or raises `ToolNotFoundError`.

The registry is intentionally simple. Production deployments often back
this with a database (so tools can be added without redeploys) but the
in-memory version is sufficient for unit tests, examples, and small
single-server deployments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

ToolHandler = Callable[..., Awaitable[object]]


class ToolNotFoundError(KeyError):
    """Raised when a tool name or specific version is not registered."""


class ToolVersionConflict(ValueError):
    """Raised when registering a tool name+version already in the registry."""


@dataclass(frozen=True)
class ToolDescriptor:
    """Metadata + handler for a single registered tool version."""

    name: str
    version: str
    required_scope: str
    handler: ToolHandler
    description: str = ""
    latency_budget_ms: Optional[int] = None
    extras: dict[str, str] = field(default_factory=dict)


class ToolRegistry:
    """In-memory registry keyed by (name, version)."""

    def __init__(self) -> None:
        self._tools: dict[tuple[str, str], ToolDescriptor] = {}
        self._latest: dict[str, str] = {}

    def register(self, descriptor: ToolDescriptor) -> None:
        """Register a new tool version.

        Raises `ToolVersionConflict` if the (name, version) pair already
        exists; this is intentional to make accidental shadowing visible.
        """
        key = (descriptor.name, descriptor.version)
        if key in self._tools:
            raise ToolVersionConflict(
                f"tool {descriptor.name!r} version {descriptor.version!r} "
                "is already registered"
            )
        self._tools[key] = descriptor
        # Track the lexicographically-greatest version as the latest. For
        # production, use semantic versioning logic rather than string
        # comparison; this suffices for v1/v2/v3 conventions.
        current_latest = self._latest.get(descriptor.name)
        if current_latest is None or descriptor.version > current_latest:
            self._latest[descriptor.name] = descriptor.version

    def resolve(
        self,
        name: str,
        version: Optional[str] = None,
    ) -> ToolDescriptor:
        """Look up a tool by name and optional version."""
        if version is None:
            version = self._latest.get(name)
            if version is None:
                raise ToolNotFoundError(f"no tool registered with name {name!r}")
        key = (name, version)
        descriptor = self._tools.get(key)
        if descriptor is None:
            raise ToolNotFoundError(
                f"tool {name!r} version {version!r} is not registered"
            )
        return descriptor

    def list_versions(self, name: str) -> list[str]:
        """Return all registered versions of a tool, in registration order."""
        return [v for (n, v) in self._tools if n == name]

    def all_names(self) -> list[str]:
        """Return every registered tool name (deduplicated)."""
        return sorted({n for (n, _v) in self._tools})

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, item) -> bool:  # type: ignore[no-untyped-def]
        if isinstance(item, tuple) and len(item) == 2:
            return item in self._tools
        if isinstance(item, str):
            return item in self._latest
        return False
