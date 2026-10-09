"""FastAPI dependencies: settings, a database session, Redis, and the admin check.

`require_admin` is the only place that decides who is an admin. Until accounts exist (W7c) it is a
static token from Settings that fails closed; W7c replaces its body with a role check, and the
routes and tests that depend on it do not change (spec xbrl-facts.md 8.2).
"""

import hashlib
import hmac
from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any

import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.api.problems import ProblemError
from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import publish_task
from marketlens.db.session import create_engine, create_session_factory

bearer = HTTPBearer(
    auto_error=False, description="The admin token (ADMIN_TOKEN) until accounts exist"
)
log = structlog.get_logger()
SettingsDep = Annotated[Settings, Depends(get_settings)]
Publisher = Callable[[Settings, str, list[Any], str], None]


async def get_session(settings: SettingsDep) -> AsyncIterator[AsyncSession]:
    """A session for one request; it never commits on its own."""
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            yield session
    finally:
        await engine.dispose()


def get_publisher() -> Publisher:
    """How the admin routes start a task; a test replaces it so nothing reaches a broker."""
    return publish_task


async def get_redis(settings: SettingsDep) -> AsyncIterator[Redis]:
    client = Redis.from_url(str(settings.redis_url))
    try:
        yield client
    finally:
        await client.aclose()


def token_fingerprint(token: str) -> str:
    """A short hash of a token, safe to log: who acted without saying what the secret is."""
    return hashlib.sha256(token.encode()).hexdigest()[:8]


async def require_admin(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: SettingsDep,
) -> str:
    """Let an admin through (spec 8.2); returns the fingerprint of the token that was used.

    503 when no token is configured (fail closed: a missing variable never opens the routes), 401
    when the request has none or the wrong one. The comparison takes the same time whatever the
    prefix that matches.
    """
    expected = settings.admin_token
    if expected is None:
        raise ProblemError(503, "Admin disabled", "no admin token is configured on this server")
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not hmac.compare_digest(
            credentials.credentials.encode(), expected.get_secret_value().encode()
        )
    ):
        raise ProblemError(
            401,
            "Unauthorized",
            "a valid admin token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    fingerprint = token_fingerprint(credentials.credentials)
    structlog.contextvars.bind_contextvars(admin=fingerprint)
    log.info("admin_action", method=request.method, path=request.url.path)
    return fingerprint
