"""Authentication and authorisation patterns for MCP servers.

This package provides three layered building blocks:

1. `oauth` — OAuth client-credentials helper for obtaining and refreshing
   service-to-service access tokens.
2. `jwt_validator` — JWT signature verification against a rotating JWKS,
   with claim validation and tenant extraction.
3. `multi_tenant` — Per-tenant scope cache backed by Redis or DynamoDB,
   with tool-call scope enforcement.

The pattern is to chain them: validate the incoming JWT, extract the tenant
identifier, look up the tenant's allowed scopes from the cache, and verify
that the requested tool call is in scope before invoking the tool.
"""

from .oauth import OAuthClient, OAuthConfig
from .jwt_validator import JWTValidator, JWKSConfig, TokenClaims
from .multi_tenant import TenantScopeStore, RedisTenantStore

__all__ = [
    "OAuthClient",
    "OAuthConfig",
    "JWTValidator",
    "JWKSConfig",
    "TokenClaims",
    "TenantScopeStore",
    "RedisTenantStore",
]
