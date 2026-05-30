# Authorization patterns

This document covers the three-layer authorization model used by the patterns in `src/mcp_enterprise/auth/`.

## The three layers

```
┌─────────────────────────────────────────────────────────┐
│  Layer 1: Service identity (OAuth client-credentials)   │
│  → mcp_enterprise.auth.oauth.OAuthClient                │
├─────────────────────────────────────────────────────────┤
│  Layer 2: Caller identity (JWT against rotating JWKS)   │
│  → mcp_enterprise.auth.jwt_validator.JWTValidator       │
├─────────────────────────────────────────────────────────┤
│  Layer 3: Tenant policy (scope cache + enforcement)     │
│  → mcp_enterprise.auth.multi_tenant.ScopeEnforcer       │
└─────────────────────────────────────────────────────────┘
```

### Why three layers, not one

A single check ("is this JWT valid?") is not enough for an enterprise MCP server. You need answers to three independent questions:

1. **Service identity** — when the MCP server calls a downstream API, what is the server's identity? (OAuth client-credentials.)
2. **Caller identity** — when a client calls the MCP server, who is the caller and which tenant do they belong to? (JWT against the IdP's JWKS.)
3. **Tenant policy** — given the caller's tenant, which tools is the tenant allowed to invoke? (Out-of-token scope cache.)

Conflating these (for example, encoding tenant scope in the JWT itself) makes scope rotation expensive: every scope change requires issuing new tokens.

## Layer 1: Service identity

`OAuthClient` is a small async wrapper around `client_credentials` that handles:

- Token caching with configurable skew
- Concurrent-refresh deduplication (one in-flight refresh, multiple callers wait on it)
- Scope and audience in the request body

```python
from mcp_enterprise.auth import OAuthClient, OAuthConfig

client = OAuthClient(OAuthConfig(
    token_url="https://idp.example.com/oauth/token",
    client_id="mcp-tool-server",
    client_secret=os.environ["MCP_OAUTH_CLIENT_SECRET"],
    scopes=["downstream.api.read", "downstream.api.write"],
    audience="https://api.example.com",
))

token = await client.get_token()
# Use token in downstream API calls.
```

## Layer 2: Caller identity

`JWTValidator` verifies inbound JWTs against the IdP's JWKS endpoint. The JWKS is cached (refresh interval defaults to one hour) and refreshed on `kid` cache miss to handle key rotation transparently.

Validation steps:

1. Parse the JWT header to read the `kid`.
2. Look up the public key in the cached JWKS; refresh JWKS on cache miss.
3. Verify the signature.
4. Verify `iss`, `aud`, `exp`, and `nbf` claims with configurable leeway.
5. Extract the tenant identifier from a configurable claim path.

The returned `TokenClaims` object carries the validated subject, tenant, scopes, and the raw claim dict.

```python
from mcp_enterprise.auth import JWTValidator, JWKSConfig

validator = JWTValidator(JWKSConfig(
    jwks_url="https://idp.example.com/.well-known/jwks.json",
    issuer="https://idp.example.com/",
    audience="mcp-tool-server",
    tenant_claim="https://example.com/tenant_id",
))

claims = await validator.validate(inbound_token)
print(claims.tenant_id)  # "tenant-acme"
```

## Layer 3: Tenant policy

This is the layer most often skipped in MCP tutorials, and the layer that breaks first in production.

The model:

- The JWT proves *who* is calling and *which tenant they belong to*.
- A separate store proves *what tools that tenant is allowed to invoke*.
- The store is consulted on every request, cached with a short TTL.

The `RedisTenantStore` implementation:

```python
from redis.asyncio import Redis
from mcp_enterprise.auth.multi_tenant import (
    RedisTenantStore,
    ScopeEnforcer,
    TenantScopes,
)

redis = Redis.from_url("redis://localhost:6379")

async def lookup_from_postgres(tenant_id: str) -> TenantScopes | None:
    """Authoritative source — called on cache miss only."""
    row = await pg.fetchrow(
        "SELECT scopes FROM tenant_policy WHERE tenant_id = $1",
        tenant_id,
    )
    if row is None:
        return None
    return TenantScopes(
        tenant_id=tenant_id,
        scopes=frozenset(row["scopes"]),
    )

store = RedisTenantStore(
    redis,
    cache_ttl_seconds=300,
    fallthrough=lookup_from_postgres,
)
enforcer = ScopeEnforcer(store)

# On every tool call:
await enforcer.check(claims.tenant_id, required_scope="salesforce.read")
```

### Why TTL plus fallthrough

A pure cache misses are slow; a pure database read is too slow for hot paths. The TTL-plus-fallthrough pattern gives you:

- Fast path: cache hit, sub-millisecond
- Slow path: cache miss, falls through to Postgres or admin API, populates cache
- Rotation: invalidate the cache key when policy changes upstream

A common mistake is to use a long TTL with no invalidation. Then scope changes take effect "when the cache expires," which is operationally confusing. Use a short TTL (5 minutes) plus explicit invalidation on policy change.

## Wiring it together

```python
# Inside your MCP request handler:

try:
    claims = await jwt_validator.validate(inbound_token)
except InvalidTokenError as e:
    return mcp_error("unauthenticated", str(e))

descriptor = tool_registry.resolve(tool_name, version=tool_version)

try:
    await scope_enforcer.check(claims.tenant_id, descriptor.required_scope)
except ScopeDeniedError as e:
    return mcp_error("forbidden", str(e))

with tool_span(tracer, ToolSpanAttributes(
    tool_name=tool_name,
    tenant_id=claims.tenant_id,
    tool_version=descriptor.version,
)):
    return await descriptor.handler(parsed_args)
```

This is the same shape used in `examples/python/basic_auth_server.py`.

## What this pattern does not solve

- **End-user delegated access.** Client-credentials gives you service identity, not end-user. For user-delegated flows, use the authorization-code grant with PKCE and propagate the user identity downstream.
- **Data-row authorization.** Tool-call scope is at the *tool* level. If `salesforce.read` is granted but a tenant should only see accounts they own, row-level filtering must happen inside the tool implementation. The scope check does not see arguments.
- **Audit logging.** The pattern emits structured logs, but compliance-grade audit (immutable, externally signed, retained) is a separate concern. Send the structured logs into your audit pipeline.

## See also

- `docs/observability-patterns.md` for OpenTelemetry conventions
- `src/mcp_enterprise/auth/` for the implementation
- `examples/python/basic_auth_server.py` for end-to-end wiring
