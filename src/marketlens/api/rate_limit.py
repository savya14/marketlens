"""The per-address rate limit of the public read routes (spec read-api.md 4, "Rate limit").

A token bucket in Redis, so every API process shares one count. The bucket holds one minute's
worth of requests and refills evenly: a page that fires ten requests at once is fine, a script
that never stops is not. It is not the EDGAR limiter (`ingestion/edgar_client.py`): that one makes
a caller wait for its turn and never allows a burst; this one answers at once, yes or no.
"""

import math
from collections.abc import AsyncIterator, Collection
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Annotated

import structlog
from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from marketlens.api.deps import SettingsDep, get_redis
from marketlens.api.problems import ProblemError
from marketlens.core.config import Settings

KEY_PREFIX = "marketlens:ratelimit:public:"
log = structlog.get_logger()

# KEYS[1] the bucket; ARGV[1] its size, which is also how many tokens a minute adds.
# Returns the milliseconds until a token is there: 0 means one was taken. Redis runs the script
# as one step and supplies the clock, so two API processes cannot both take the last token.
TAKE_TOKEN = """
local size = tonumber(ARGV[1])
local per_ms = size / 60000
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
local bucket = redis.call('HMGET', KEYS[1], 'tokens', 'at')
local tokens = tonumber(bucket[1]) or size
local at = tonumber(bucket[2]) or now
tokens = math.min(size, tokens + math.max(0, now - at) * per_ms)
local wait = 0
if tokens >= 1 then
  tokens = tokens - 1
else
  wait = math.ceil((1 - tokens) / per_ms)
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'at', now)
redis.call('PEXPIRE', KEYS[1], 60000)
return wait
"""

# KEYS[1] the bucket. A bucket that has disappeared is a full one and stays that way: adding to it
# would create a bucket of one token. TAKE_TOKEN never counts more than the size, so no check here.
GIVE_BACK_TOKEN = """
if redis.call('EXISTS', KEYS[1]) == 1 then
  redis.call('HINCRBYFLOAT', KEYS[1], 'tokens', 1)
end
"""


def parse_ip(value: str) -> IPv4Address | IPv6Address | None:
    try:
        return ip_address(value.strip())
    except ValueError:
        return None


def client_ip(request: Request, trusted_proxies: Collection[IPv4Address | IPv6Address]) -> str:
    """The address a request is counted under (spec web-setup.md 2).

    The one place that decides it. `X-Forwarded-For` counts only when the connection comes from
    a trusted proxy, because any other client can write what it likes there and would get a new
    bucket each time. The last entry is the one the proxy itself wrote. Whatever is not an
    address falls back to the socket's.
    """
    if request.client is None:
        return "unknown"
    peer = request.client.host
    if parse_ip(peer) not in trusted_proxies:
        return peer
    forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
    client = parse_ip(forwarded.rpartition(",")[2])
    return str(client) if client else peer


def is_web_server(request: Request, settings: Settings) -> bool:
    """Whether the web app's server sent this request.

    It is known by the socket's address and by nothing else: `client_ip` can return an address that
    came from a header, so a visitor behind Caddy must never be compared with `web_server_ips`.
    """
    return request.client is not None and parse_ip(request.client.host) in settings.web_server_ips


def limit_for(request: Request, settings: Settings) -> tuple[str, int]:
    """The bucket a request is counted in, and how many requests a minute it holds.

    The web app's server has a larger one, because it asks for every visitor's pages.
    """
    if request.client is not None and is_web_server(request, settings):
        return request.client.host, settings.web_rate_limit_per_minute
    return client_ip(request, settings.trusted_proxy_ips), settings.public_rate_limit_per_minute


async def take_token(redis: Redis, address: str, per_minute: int) -> int:
    """Take one request from the address's bucket; the seconds to wait, 0 if it was allowed."""
    script = redis.register_script(TAKE_TOKEN)  # sent once, then called by its hash
    wait_ms = int(await script(keys=[KEY_PREFIX + address], args=[per_minute]))
    return math.ceil(wait_ms / 1000)


async def give_back_token(redis: Redis, address: str) -> None:
    """Undo one `take_token` of the address, as if the request had not been made."""
    await redis.register_script(GIVE_BACK_TOKEN)(keys=[KEY_PREFIX + address])


async def limit_public_reads(
    request: Request, settings: SettingsDep, redis: Annotated[Redis, Depends(get_redis)]
) -> AsyncIterator[None]:
    """Router dependency of every public /v1 route: a 429 with `Retry-After` over the limit.

    A 404 for the web app's server is not counted (spec launch.md 8). All visitors' pages share its
    bucket and Next does not cache a 404, so one visitor asking for made-up filings could empty it
    for everybody. A visitor's own 404s are counted like any other request.

    If Redis cannot answer, the request goes through and the failure is logged: what is served
    is in Postgres, and TRD 10 asks for a degraded service when a dependency fails, not none.
    """
    address, per_minute = limit_for(request, settings)
    wait, counted = 0, False
    try:
        wait = await take_token(redis, address, per_minute)
        counted = True
    except (RedisError, OSError) as exc:
        log.warning("rate_limit_unavailable", error=type(exc).__name__)
    if wait:
        raise ProblemError(
            429,
            "Too many requests",
            f"the limit is {per_minute} requests a minute; try again in {wait} s",
            headers={"Retry-After": str(wait)},
        )
    try:
        yield  # the route runs here, and what it raises arrives here
    except ProblemError as problem:
        if problem.status == 404 and counted and is_web_server(request, settings):
            try:
                await give_back_token(redis, address)
            except (RedisError, OSError) as exc:
                log.warning("rate_limit_unavailable", error=type(exc).__name__)
        raise
