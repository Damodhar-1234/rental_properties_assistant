"""Bearer-token authentication for mobile clients."""

import asyncio
import logging
import time
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .settings import Settings

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


class Authenticator:
    REFRESH_SECONDS = 3600
    MIN_REFETCH_SECONDS = 30

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = (
            jwt.PyJWKClient(settings.jwt_jwks_url, timeout=5) if settings.jwt_jwks_url else None
        )
        self._keys: dict[str, Any] = {}
        self._fetched_at = float("-inf")
        self._attempted_at = float("-inf")
        self._lock = asyncio.Lock()

    async def user_id(self, token: str) -> str:
        """Return the token's subject, or raise jwt.PyJWTError."""
        if self._client:
            kid = jwt.get_unverified_header(token).get("kid")
            key, algorithms = await self._signing_key(str(kid)), ["RS256", "ES256"]
        elif self._settings.jwt_dev_secret:
            key, algorithms = self._settings.jwt_dev_secret.get_secret_value(), ["HS256"]
        else:
            raise jwt.InvalidTokenError("no authentication method is configured")

        claims = jwt.decode(
            token,
            key,
            algorithms=algorithms,
            audience=self._settings.jwt_audience,
            issuer=self._settings.jwt_issuer,
            options={"require": ["exp", "sub"]},
            leeway=30,
        )
        return str(claims["sub"])

    async def _signing_key(self, kid: str) -> Any:
        assert self._client  # noqa: S101
        if self._needs_fetch(kid):
            async with self._lock:
                # The throttle stops made-up key ids from turning into JWKS requests.
                if (
                    self._needs_fetch(kid)
                    and time.monotonic() - self._attempted_at > self.MIN_REFETCH_SECONDS
                ):
                    self._attempted_at = time.monotonic()
                    try:
                        jwks = await asyncio.to_thread(self._client.get_jwk_set, refresh=True)
                        self._keys = {k.key_id: k.key for k in jwks.keys if k.key_id}
                        self._fetched_at = time.monotonic()
                    except jwt.PyJWTError:
                        logger.exception("jwks refresh failed; keeping previous keys")
        if kid not in self._keys:
            raise jwt.InvalidTokenError("unknown signing key")
        return self._keys[kid]

    def _needs_fetch(self, kid: str) -> bool:
        expired = time.monotonic() - self._fetched_at > self.REFRESH_SECONDS
        return expired or kid not in self._keys


async def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    try:
        if credentials is None:
            raise jwt.InvalidTokenError("missing token")
        authenticator: Authenticator = request.app.state.authenticator
        return await authenticator.user_id(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            401, detail="unauthorized", headers={"WWW-Authenticate": "Bearer"}
        ) from exc


CurrentUser = Annotated[str, Depends(current_user)]
