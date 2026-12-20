"""FastAPI dependencies: settings, a database session, Redis, and the admin check.

The process keeps one SQLAlchemy engine and one Redis client per URL (spec read-api.md 4,
"Connections"). An engine is a connection pool: one per request would open a new connection, with
its TCP and password handshake, for every request and keep none of them. They are found by the URL
in Settings, so a test that overrides Settings gets its own, and `close_clients` ends them.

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
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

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

# A request waits for Redis at most this long before it goes on without it or fails.
REDIS_TIMEOUT_SECONDS = 1.0

_engines: dict[str, AsyncEngine] = {}
_redis_clients: dict[str, Redis] = {}


def engine_for(settings: Settings) -> AsyncEngine:
    """This process's engine for the database in Settings, made on first use.

    There is no `await` between the look-up and the store, so two requests cannot make two.
    """
    url = str(settings.database_url)
    if url not in _engines:
        _engines[url] = create_engine(url)
    return _engines[url]


def redis_for(settings: Settings) -> Redis:
    """This process's Redis client for the URL in Settings, made on first use.

    One immediate retry covers a pooled connection that Redis closed while it was idle; more
    would only make requests wait when Redis is down.
    """
    url = str(settings.redis_url)
    if url not in _redis_clients:
        _redis_clients[url] = Redis.from_url(
            url,
            socket_timeout=REDIS_TIMEOUT_SECONDS,
            socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
            retry=Retry(NoBackoff(), 1),
        )
    return _redis_clients[url]


async def close_clients() -> None:
    """Close every engine and Redis client of this process: at shutdown, and after a test.

    Their connections belong to the event loop that opened them, so a test must call this before
    its loop ends (httpx's ASGI transport does not run the app's lifespan).
    """
    while _engines:
        _, engine = _engines.popitem()
        await engine.dispose()
    while _redis_clients:
        _, client = _redis_clients.popitem()
        await client.aclose()


async def get_session(settings: SettingsDep) -> AsyncIterator[AsyncSession]:
    """A session for one request, on a pooled connection; it never commits on its own."""
    async with create_session_factory(engine_for(settings))() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_publisher() -> Publisher:
    """How the admin routes start a task; a test replaces it so nothing reaches a broker."""
    return publish_task


async def get_redis(settings: SettingsDep) -> Redis:
    return redis_for(settings)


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
