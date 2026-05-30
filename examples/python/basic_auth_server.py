"""Minimal MCP tool server with JWT validation + scope enforcement.

What this example shows
-----------------------

1. JWTs from a configured JWKS endpoint are validated on every request.
2. The tenant identifier is extracted from a configurable claim.
3. The required scope for the requested tool is looked up from the tool
   registry.
4. The tenant-scope store is consulted to verify the tenant is allowed
   to call that scope.
5. The tool invocation is wrapped in an OpenTelemetry span with the
   standard MCP attributes.

This is not a real MCP transport. It is a request handler shape you can
plug into stdio, HTTP, or websocket MCP transports. See the MCP SDKs at
github.com/modelcontextprotocol for transport details.

Run
---

    pip install -r requirements.txt
    python examples/python/basic_auth_server.py

The example fakes JWT and Redis with in-memory mocks so it runs without
external dependencies. In production, swap the mocks for real JWKS and
Redis clients.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from mcp_enterprise.auth import TokenClaims
from mcp_enterprise.auth.multi_tenant import (
    RedisTenantStore,
    ScopeDeniedError,
    ScopeEnforcer,
    TenantScopes,
)
from mcp_enterprise.observability.tracing import (
    ToolSpanAttributes,
    setup_tracer,
    tool_span,
)
from mcp_enterprise.registry import ToolDescriptor, ToolRegistry


# ---------------------------------------------------------------------------
# In-memory mocks so the example runs without Redis or a real IdP.
# ---------------------------------------------------------------------------


class InMemoryRedis:
    """Minimal stand-in for `redis.asyncio.Redis` for the example."""

    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self._store.get(key)

    async def setex(self, key: str, _ttl: int, value: str) -> None:
        self._store[key] = value

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)


# ---------------------------------------------------------------------------
# Example tool implementations.
# ---------------------------------------------------------------------------


@dataclass
class AccountSearchRequest:
    query: str
    limit: int = 10


async def search_accounts_v1(req: AccountSearchRequest) -> list[dict]:
    """Pretend-Salesforce search. v1 returns three fields per record."""
    return [
        {"id": f"acc-{i}", "name": f"Account {i}", "owner": "demo"}
        for i in range(min(req.limit, 3))
    ]


async def search_accounts_v2(req: AccountSearchRequest) -> list[dict]:
    """v2 returns nine fields, including computed health score."""
    base = await search_accounts_v1(req)
    return [
        {**row, "industry": "demo", "annual_revenue": 0, "health_score": 0.5}
        for row in base
    ]


# ---------------------------------------------------------------------------
# Server-side request handler.
# ---------------------------------------------------------------------------


class MCPToolServer:
    def __init__(
        self,
        registry: ToolRegistry,
        scope_enforcer: ScopeEnforcer,
        tracer,  # type: ignore[no-untyped-def]
    ) -> None:
        self._registry = registry
        self._enforcer = scope_enforcer
        self._tracer = tracer

    async def call_tool(
        self,
        claims: TokenClaims,
        tool_name: str,
        args: dict,
        *,
        version: str | None = None,
    ) -> object:
        descriptor = self._registry.resolve(tool_name, version=version)
        await self._enforcer.check(claims.tenant_id, descriptor.required_scope)

        attrs = ToolSpanAttributes(
            tool_name=tool_name,
            tenant_id=claims.tenant_id,
            tool_version=descriptor.version,
        )

        with tool_span(self._tracer, attrs) as span:
            result = await descriptor.handler(AccountSearchRequest(**args))
            if isinstance(result, list):
                span.set_attribute("mcp.result_count", len(result))
            return result


# ---------------------------------------------------------------------------
# Example wiring + run.
# ---------------------------------------------------------------------------


async def main() -> None:
    tracer = setup_tracer(service_name="example-mcp-server")

    registry = ToolRegistry()
    registry.register(
        ToolDescriptor(
            name="salesforce.search_accounts",
            version="v1",
            required_scope="salesforce.read",
            handler=search_accounts_v1,
            description="Search Salesforce accounts (legacy v1 schema).",
        )
    )
    registry.register(
        ToolDescriptor(
            name="salesforce.search_accounts",
            version="v2",
            required_scope="salesforce.read",
            handler=search_accounts_v2,
            description="Search Salesforce accounts with health-score enrichment.",
        )
    )

    redis = InMemoryRedis()
    store = RedisTenantStore(
        redis,
        cache_ttl_seconds=60,
        fallthrough=_authoritative_lookup,
    )
    enforcer = ScopeEnforcer(store)
    server = MCPToolServer(registry, enforcer, tracer)

    # Simulate two tenants calling the tool: one allowed, one denied.
    allowed_claims = TokenClaims(
        subject="user-1",
        tenant_id="tenant-acme",
        scopes=["salesforce.read"],
    )
    denied_claims = TokenClaims(
        subject="user-2",
        tenant_id="tenant-finance",
        scopes=["finance.read"],
    )

    print("\n--- tenant-acme calls latest version ---")
    result = await server.call_tool(
        allowed_claims,
        "salesforce.search_accounts",
        {"query": "demo", "limit": 5},
    )
    print(f"result: {result}")

    print("\n--- tenant-finance is denied ---")
    try:
        await server.call_tool(
            denied_claims,
            "salesforce.search_accounts",
            {"query": "demo"},
        )
    except ScopeDeniedError as e:
        print(f"denied: {e}")


async def _authoritative_lookup(tenant_id: str) -> TenantScopes | None:
    """Stand-in for the real upstream scope source (Postgres, admin API)."""
    catalogue = {
        "tenant-acme": frozenset({"salesforce.read", "salesforce.write"}),
        "tenant-finance": frozenset({"finance.read"}),
    }
    if tenant_id not in catalogue:
        return None
    return TenantScopes(tenant_id=tenant_id, scopes=catalogue[tenant_id])


if __name__ == "__main__":
    asyncio.run(main())
