"""Tests for the versioned tool registry."""

from __future__ import annotations

import pytest

from mcp_enterprise.registry import (
    ToolDescriptor,
    ToolNotFoundError,
    ToolRegistry,
    ToolVersionConflict,
)


async def _noop_handler(*_args, **_kwargs):
    return None


def _descriptor(name: str, version: str, scope: str = "demo.read") -> ToolDescriptor:
    return ToolDescriptor(
        name=name,
        version=version,
        required_scope=scope,
        handler=_noop_handler,
    )


def test_register_and_resolve_latest():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.a", "v1"))
    registry.register(_descriptor("tool.a", "v2"))

    latest = registry.resolve("tool.a")
    assert latest.version == "v2"


def test_register_and_resolve_specific_version():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.a", "v1"))
    registry.register(_descriptor("tool.a", "v2"))

    v1 = registry.resolve("tool.a", version="v1")
    assert v1.version == "v1"


def test_resolve_unknown_tool():
    registry = ToolRegistry()
    with pytest.raises(ToolNotFoundError):
        registry.resolve("tool.does_not_exist")


def test_resolve_unknown_version():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.a", "v1"))
    with pytest.raises(ToolNotFoundError):
        registry.resolve("tool.a", version="v99")


def test_duplicate_registration_raises():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.a", "v1"))
    with pytest.raises(ToolVersionConflict):
        registry.register(_descriptor("tool.a", "v1"))


def test_list_versions():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.a", "v1"))
    registry.register(_descriptor("tool.a", "v2"))
    registry.register(_descriptor("tool.b", "v1"))

    versions = registry.list_versions("tool.a")
    assert sorted(versions) == ["v1", "v2"]


def test_all_names_returns_sorted_unique():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.b", "v1"))
    registry.register(_descriptor("tool.a", "v1"))
    registry.register(_descriptor("tool.a", "v2"))

    assert registry.all_names() == ["tool.a", "tool.b"]


def test_contains_tuple_and_string():
    registry = ToolRegistry()
    registry.register(_descriptor("tool.a", "v1"))
    assert ("tool.a", "v1") in registry
    assert "tool.a" in registry
    assert "tool.b" not in registry
    assert ("tool.a", "v99") not in registry
