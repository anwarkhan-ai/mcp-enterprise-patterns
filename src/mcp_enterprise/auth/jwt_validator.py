"""JWT signature validation against a rotating JWKS endpoint.

Pattern: MCP servers exposed to enterprise clients should validate inbound
JWTs against the issuer's published JWKS rather than against a single
hard-coded key. JWKS endpoints rotate keys; this validator caches the
key set and refreshes on `kid` cache miss.

Includes claim validation (issuer, audience, expiry) and tenant extraction
from a configurable claim path.

Example:
    >>> validator = JWTValidator(JWKSConfig(
    ...     jwks_url="https://idp.example.com/.well-known/jwks.json",
    ...     issuer="https://idp.example.com/",
    ...     audience="mcp-tool-server",
    ...     tenant_claim="https://example.com/tenant_id",
    ... ))
    >>> claims = await validator.validate(token)
    >>> claims.tenant_id
    'tenant-acme'
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
import jwt
import structlog
from jwt.algorithms import RSAAlgorithm

logger = structlog.get_logger(__name__)


class InvalidTokenError(Exception):
    """Raised when a JWT fails validation."""


@dataclass
class JWKSConfig:
    """Configuration for JWT validation against a JWKS endpoint."""

    jwks_url: str
    issuer: str
    audience: str
    tenant_claim: str = "tenant_id"
    """JSON path or claim name from which to extract the tenant identifier."""
    leeway_seconds: int = 30
    """Clock-skew tolerance for `exp` and `nbf` claim validation."""
    cache_ttl_seconds: int = 3600
    """Refresh the JWKS at most this often."""


@dataclass
class TokenClaims:
    """Parsed and validated JWT claims relevant to multi-tenant authorization."""

    subject: str
    tenant_id: str
    scopes: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


class JWTValidator:
    """Validate JWTs against a cached, refreshable JWKS."""

    def __init__(
        self,
        config: JWKSConfig,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._config = config
        self._http = http_client or httpx.AsyncClient(timeout=5.0)
        self._jwks_keys: dict[str, Any] = {}
        self._jwks_fetched_at: float = 0
        self._lock = asyncio.Lock()

    async def validate(self, token: str) -> TokenClaims:
        """Validate a JWT and return its claims as a `TokenClaims` object.

        Raises `InvalidTokenError` if the signature, issuer, audience, or
        expiry checks fail.
        """
        try:
            unverified_header = jwt.get_unverified_header(token)
        except jwt.DecodeError as e:
            raise InvalidTokenError(f"malformed token header: {e}") from e

        kid = unverified_header.get("kid")
        if not kid:
            raise InvalidTokenError("token header missing 'kid'")

        public_key = await self._get_public_key(kid)

        try:
            decoded = jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=self._config.audience,
                issuer=self._config.issuer,
                leeway=self._config.leeway_seconds,
            )
        except jwt.ExpiredSignatureError as e:
            raise InvalidTokenError("token expired") from e
        except jwt.InvalidAudienceError as e:
            raise InvalidTokenError(
                f"audience mismatch (expected {self._config.audience!r})"
            ) from e
        except jwt.InvalidIssuerError as e:
            raise InvalidTokenError(
                f"issuer mismatch (expected {self._config.issuer!r})"
            ) from e
        except jwt.PyJWTError as e:
            raise InvalidTokenError(f"token validation failed: {e}") from e

        tenant_id = decoded.get(self._config.tenant_claim)
        if not tenant_id:
            raise InvalidTokenError(
                f"token missing tenant claim {self._config.tenant_claim!r}"
            )

        scope_raw = decoded.get("scope") or decoded.get("scp", "")
        if isinstance(scope_raw, str):
            scopes = scope_raw.split()
        elif isinstance(scope_raw, list):
            scopes = list(scope_raw)
        else:
            scopes = []

        return TokenClaims(
            subject=decoded.get("sub", ""),
            tenant_id=tenant_id,
            scopes=scopes,
            raw=decoded,
        )

    async def _get_public_key(self, kid: str) -> Any:
        if kid in self._jwks_keys and not self._jwks_stale():
            return self._jwks_keys[kid]

        async with self._lock:
            if kid in self._jwks_keys and not self._jwks_stale():
                return self._jwks_keys[kid]
            await self._refresh_jwks()

        key = self._jwks_keys.get(kid)
        if key is None:
            raise InvalidTokenError(f"unknown signing key kid={kid!r}")
        return key

    def _jwks_stale(self) -> bool:
        return (time.time() - self._jwks_fetched_at) > self._config.cache_ttl_seconds

    async def _refresh_jwks(self) -> None:
        logger.info("jwks.refresh.start", jwks_url=self._config.jwks_url)
        response = await self._http.get(self._config.jwks_url)
        response.raise_for_status()
        jwks = response.json()

        new_keys: dict[str, Any] = {}
        for key_dict in jwks.get("keys", []):
            kid = key_dict.get("kid")
            if not kid:
                continue
            try:
                new_keys[kid] = RSAAlgorithm.from_jwk(key_dict)
            except Exception as e:  # noqa: BLE001
                logger.warning("jwks.key.parse_failed", kid=kid, error=str(e))

        self._jwks_keys = new_keys
        self._jwks_fetched_at = time.time()
        logger.info("jwks.refresh.complete", key_count=len(new_keys))

    async def aclose(self) -> None:
        await self._http.aclose()
