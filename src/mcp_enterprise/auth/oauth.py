"""OAuth 2.0 client-credentials flow for MCP tool servers.

Pattern: an MCP tool server often needs to call downstream APIs on behalf
of itself, not on behalf of an end user. The client-credentials grant
gives the server a short-lived access token tied to its own identity.

This module wraps the token-fetch-and-refresh loop so callers don't have
to think about token expiry, refresh races, or retry handling.

Example:
    >>> from mcp_enterprise.auth import OAuthClient, OAuthConfig
    >>> client = OAuthClient(OAuthConfig(
    ...     token_url="https://idp.example.com/oauth/token",
    ...     client_id="mcp-tool-server",
    ...     client_secret="...",
    ...     scopes=["downstream.api.read"],
    ... ))
    >>> token = await client.get_token()
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

import httpx
import structlog

logger = structlog.get_logger(__name__)


@dataclass
class OAuthConfig:
    """Configuration for the OAuth client-credentials flow."""

    token_url: str
    client_id: str
    client_secret: str
    scopes: list[str] = field(default_factory=list)
    audience: Optional[str] = None
    refresh_skew_seconds: int = 60
    """Refresh the token this many seconds before it actually expires."""


@dataclass
class _CachedToken:
    access_token: str
    expires_at: float

    def is_expired(self, skew_seconds: int) -> bool:
        return time.time() >= (self.expires_at - skew_seconds)


class OAuthClient:
    """Client-credentials OAuth client with in-memory token caching.

    Thread-safe via an asyncio Lock around the refresh path. Multiple
    concurrent callers that hit a near-expiry token will wait on the
    single in-flight refresh rather than stampeding the IdP.
    """

    def __init__(
        self,
        config: OAuthConfig,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._config = config
        self._http = http_client or httpx.AsyncClient(timeout=10.0)
        self._cached: Optional[_CachedToken] = None
        self._lock = asyncio.Lock()

    async def get_token(self) -> str:
        """Return a valid access token, refreshing if necessary."""
        if self._cached and not self._cached.is_expired(
            self._config.refresh_skew_seconds
        ):
            return self._cached.access_token

        async with self._lock:
            # Re-check inside the lock to avoid duplicate refreshes.
            if self._cached and not self._cached.is_expired(
                self._config.refresh_skew_seconds
            ):
                return self._cached.access_token
            self._cached = await self._fetch_token()
            return self._cached.access_token

    async def _fetch_token(self) -> _CachedToken:
        data = {
            "grant_type": "client_credentials",
            "client_id": self._config.client_id,
            "client_secret": self._config.client_secret,
        }
        if self._config.scopes:
            data["scope"] = " ".join(self._config.scopes)
        if self._config.audience:
            data["audience"] = self._config.audience

        logger.info(
            "oauth.fetch_token.start",
            token_url=self._config.token_url,
            client_id=self._config.client_id,
            scopes=self._config.scopes,
        )

        response = await self._http.post(self._config.token_url, data=data)
        response.raise_for_status()
        payload = response.json()

        access_token = payload["access_token"]
        expires_in = int(payload.get("expires_in", 3600))
        expires_at = time.time() + expires_in

        logger.info(
            "oauth.fetch_token.success",
            expires_in=expires_in,
            scopes=self._config.scopes,
        )

        return _CachedToken(access_token=access_token, expires_at=expires_at)

    async def aclose(self) -> None:
        await self._http.aclose()
