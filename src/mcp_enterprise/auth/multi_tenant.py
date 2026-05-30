"""Multi-tenant scope enforcement for MCP tool servers.

Pattern: in a multi-tenant MCP deployment each tenant gets a different
subset of the tool catalogue. A salesforce-style tenant might be allowed
the `salesforce.read` and `salesforce.write` tools; a finance tenant
might be limited to `finance.read`. The mapping lives outside the JWT
(JWT is identity, scope-cache is policy) so it can be rotated without
issuing new tokens.

This module defines:

- `TenantScopeStore`: protocol that any backend can implement.
- `RedisTenantStore`: production-ready Redis implementation with TTL-based
  caching and a fall-through to a slow authoritative source.
- `ScopeEnforcer`: middleware-style helper that wraps a tool invocation
  with a tenant-and-scope check.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional, Protocol

import structlog

logger = structlog.get_logger(__name__)


class ScopeDeniedError(Exception):
    """Raised when a tool invocation is denied by tenant-scope policy."""


@dataclass(frozen=True)
class TenantScopes:
    """The set of tool scopes a tenant is allowed to invoke."""

    tenant_id: str
    scopes: frozenset[str]

    def allows(self, required_scope: str) -> bool:
        return required_scope in self.scopes


class TenantScopeStore(Protocol):
    """Protocol for any backend that resolves a tenant to allowed scopes."""

    async def get(self, tenant_id: str) -> Optional[TenantScopes]: ...


class RedisTenantStore:
    """Redis-backed tenant-scope store with TTL caching.

    The cache key shape is `mcp:tenant:{tenant_id}:scopes`. Values are
    space-separated scope strings. A `None` return means the tenant is
    not provisioned; an empty `TenantScopes` means the tenant exists but
    has no tool access (a real state worth distinguishing).

    A `fallthrough` callable can be supplied to refresh the cache from an
    authoritative store (Postgres, DynamoDB, an internal admin API) on
    cache miss.
    """

    def __init__(
        self,
        redis_client,  # type: ignore[no-untyped-def]
        *,
        cache_ttl_seconds: int = 300,
        fallthrough: Optional[
            Callable[[str], Awaitable[Optional[TenantScopes]]]
        ] = None,
    ) -> None:
        self._redis = redis_client
        self._ttl = cache_ttl_seconds
        self._fallthrough = fallthrough

    async def get(self, tenant_id: str) -> Optional[TenantScopes]:
        cache_key = self._cache_key(tenant_id)
        cached = await self._redis.get(cache_key)

        if cached is not None:
            decoded = (
                cached.decode("utf-8") if isinstance(cached, bytes) else cached
            )
            return self._deserialize(tenant_id, decoded)

        if self._fallthrough is None:
            return None

        logger.info("tenant_scope.cache_miss", tenant_id=tenant_id)
        fetched = await self._fallthrough(tenant_id)
        if fetched is None:
            await self._redis.setex(cache_key, self._ttl, "__none__")
            return None

        await self._redis.setex(cache_key, self._ttl, self._serialize(fetched))
        return fetched

    async def invalidate(self, tenant_id: str) -> None:
        await self._redis.delete(self._cache_key(tenant_id))

    @staticmethod
    def _cache_key(tenant_id: str) -> str:
        return f"mcp:tenant:{tenant_id}:scopes"

    @staticmethod
    def _serialize(scopes: TenantScopes) -> str:
        return " ".join(sorted(scopes.scopes))

    @staticmethod
    def _deserialize(tenant_id: str, raw: str) -> Optional[TenantScopes]:
        if raw == "__none__":
            return None
        return TenantScopes(
            tenant_id=tenant_id,
            scopes=frozenset(raw.split()) if raw else frozenset(),
        )


class ScopeEnforcer:
    """Wraps tool invocation with a tenant-and-scope check.

    Usage:

        enforcer = ScopeEnforcer(store)

        async def call_tool(claims, tool_name, args):
            required = TOOL_SCOPE_MAP[tool_name]
            await enforcer.check(claims.tenant_id, required)
            return await invoke_tool(tool_name, args)
    """

    def __init__(self, store: TenantScopeStore) -> None:
        self._store = store

    async def check(self, tenant_id: str, required_scope: str) -> None:
        scopes = await self._store.get(tenant_id)
        if scopes is None:
            logger.warning("scope.denied", tenant_id=tenant_id, reason="unprovisioned")
            raise ScopeDeniedError(
                f"tenant {tenant_id!r} is not provisioned for tool access"
            )
        if not scopes.allows(required_scope):
            logger.warning(
                "scope.denied",
                tenant_id=tenant_id,
                required=required_scope,
                granted=sorted(scopes.scopes),
            )
            raise ScopeDeniedError(
                f"tenant {tenant_id!r} does not have scope {required_scope!r}"
            )
        logger.debug(
            "scope.allowed",
            tenant_id=tenant_id,
            required=required_scope,
            ts=time.time(),
        )
