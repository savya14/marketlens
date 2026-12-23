"""Rate-limited, cached async client for SEC EDGAR.

Spec: docs/specs/edgar-client.md
"""

from __future__ import annotations

import asyncio
import html
import json
import math
import os
import re
import tempfile
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Self

import httpx
import structlog
from redis.asyncio import Redis
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from marketlens.core.errors import MarketLensError

log = structlog.get_logger()

# Redis key that stops all SEC work, for every worker, after a 403. It expires on its own so
# the system recovers without a human, but does not hammer the SEC in the meantime.
BLOCK_KEY = "edgar:blocked"
BLOCK_TTL_SECONDS = 3600
# The token bucket every worker shares, so adding workers cannot raise the request rate.
BUCKET_KEY = "edgar:bucket"

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_PAGE_URL = "https://data.sec.gov/submissions/{name}"
COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{filename}"

# How long a cached JSON entry stays fresh. Filing documents never change once filed.
SUBMISSIONS_TTL = 10 * 60  # TRD section 4
COMPANY_FACTS_TTL = 60 * 60
TICKER_MAP_TTL = 24 * 60 * 60

# Retries wait with exponential backoff and full jitter, never longer than this. A Retry-After
# above it is not waited out: the call fails at once and the task retries later.
MAX_WAIT_SECONDS = 60
# Full jitter can come out as almost zero; this floor keeps a retry from being instant.
MIN_BACKOFF_SECONDS = 0.1

# Timeouts in seconds. Company facts and filing documents are large, so they get a longer read.
CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 30.0
LARGE_READ_TIMEOUT = 120.0
WRITE_TIMEOUT = 10.0
POOL_TIMEOUT = 10.0

# A User-Agent must contain something shaped like name@domain.tld (SEC fair-access rule).
_EMAIL = re.compile(r"\S+@\S+\.\S+")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
MAX_TITLE_CHARS = 100
# The dashed accession number the database uses as its natural key, e.g. 0000320193-24-000123.
_ACCESSION = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")

# --------------------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------------------


class EdgarError(MarketLensError):
    """Base error for SEC requests; also raised for unexpected 4xx."""

    status_code: int | None

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class EdgarConfigError(EdgarError):
    """Missing or invalid User-Agent."""


class EdgarNotFound(EdgarError):
    """404."""


class EdgarUnavailable(EdgarError):
    """429, 5xx, timeouts, transport errors, or retries exhausted."""


class EdgarBlocked(EdgarError):
    """403, or the shared stop flag is set."""


# --------------------------------------------------------------------------------------
# Input validation
# --------------------------------------------------------------------------------------


def _normalise_cik(cik: int | str) -> int:
    """Accept an int or a string of digits; return the CIK as a non-negative int."""
    # bool is a subclass of int in Python, so True would otherwise pass as CIK 1.
    if isinstance(cik, bool):
        raise ValueError(f"invalid CIK: {cik!r}")
    if isinstance(cik, int):
        if cik < 0:
            raise ValueError(f"invalid CIK: {cik!r}")
        return cik
    # isdigit() alone is true for digits in other scripts and for superscripts, so also require
    # ASCII: a CIK is the digits 0-9 and nothing else.
    if not cik or not (cik.isascii() and cik.isdigit()):
        raise ValueError(f"invalid CIK: {cik!r}")
    return int(cik)


def _validate_accession(accession_no: str) -> str:
    """The dashed form NNNNNNNNNN-YY-NNNNNN; the Archives URL uses it without the dashes."""
    if not _ACCESSION.fullmatch(accession_no):
        raise ValueError(f"invalid accession number: {accession_no!r}")
    return accession_no


def _validate_name(name: str) -> str:
    """A file or page name that can never point outside the cache directory."""
    if not name or "/" in name or "\\" in name or ".." in name or "\0" in name:
        raise ValueError(f"invalid file name: {name!r}")
    return name


# --------------------------------------------------------------------------------------
# What to request: one description per endpoint, built (and validated) before any I/O
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Request:
    url: str
    cache_path: PurePosixPath  # relative to the cache directory
    ttl: float | None  # seconds a cache entry stays fresh; None means forever
    read_timeout: float
    is_json: bool


def _ticker_map_request() -> _Request:
    return _Request(
        url=TICKER_MAP_URL,
        cache_path=PurePosixPath("_json/ticker_map.json"),
        ttl=TICKER_MAP_TTL,
        read_timeout=READ_TIMEOUT,
        is_json=True,
    )


def _submissions_request(cik: int | str) -> _Request:
    cik10 = f"{_normalise_cik(cik):010d}"
    return _Request(
        url=SUBMISSIONS_URL.format(cik=int(cik10)),
        cache_path=PurePosixPath(f"_json/submissions/CIK{cik10}.json"),
        ttl=SUBMISSIONS_TTL,
        read_timeout=READ_TIMEOUT,
        is_json=True,
    )


def _page_request(cik: int | str, name: str) -> _Request:
    _normalise_cik(cik)  # the page name already carries the CIK; this only rejects bad input
    name = _validate_name(name)
    return _Request(
        url=SUBMISSIONS_PAGE_URL.format(name=name),
        cache_path=PurePosixPath(f"_json/submissions/{name}"),
        ttl=SUBMISSIONS_TTL,
        read_timeout=READ_TIMEOUT,
        is_json=True,
    )


def _facts_request(cik: int | str) -> _Request:
    cik10 = f"{_normalise_cik(cik):010d}"
    return _Request(
        url=COMPANY_FACTS_URL.format(cik=int(cik10)),
        cache_path=PurePosixPath(f"_json/companyfacts/CIK{cik10}.json"),
        ttl=COMPANY_FACTS_TTL,
        read_timeout=LARGE_READ_TIMEOUT,
        is_json=True,
    )


def _document_request(cik: int | str, accession_no: str, filename: str) -> _Request:
    cik_int = _normalise_cik(cik)
    accession_no = _validate_accession(accession_no)
    filename = _validate_name(filename)
    return _Request(
        # The Archives want the CIK unpadded and the accession number without dashes.
        url=ARCHIVES_URL.format(
            cik=cik_int, accession=accession_no.replace("-", ""), filename=filename
        ),
        cache_path=PurePosixPath(f"{cik_int:010d}/{accession_no}/{filename}"),
        ttl=None,
        read_timeout=LARGE_READ_TIMEOUT,
        is_json=False,
    )


def _parse_json_object(body: bytes, url: str) -> dict[str, Any]:
    try:
        data = json.loads(body)
    except ValueError as exc:  # includes JSONDecodeError and UnicodeDecodeError
        raise EdgarError(f"invalid JSON from {url}") from exc
    if not isinstance(data, dict):
        raise EdgarError(f"expected a JSON object from {url}")
    return data


def _page_title(page: str) -> str | None:
    """The title of an error page on one line, or None. Only the title: the page itself can name the
    address the request came from, and this goes into logs."""
    found = _TITLE.search(page)
    title = " ".join(html.unescape(found[1]).split()) if found else ""
    return title[:MAX_TITLE_CHARS] or None


def _parse_retry_after(value: str | None) -> float | None:
    """Retry-After as whole seconds, or None. An HTTP date, a decimal or a negative is ignored."""
    if value is None:
        return None
    value = value.strip()
    if not value.isascii() or not value.isdigit():
        return None
    return float(int(value))


class _Transient(Exception):
    """One failed attempt that is worth retrying: 429, 5xx, a timeout or a transport error.

    It stays inside this module; the caller sees EdgarUnavailable once the attempts run out.
    """

    def __init__(
        self, message: str, *, status_code: int | None = None, retry_after: float | None = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


_backoff = wait_random_exponential(multiplier=1, max=MAX_WAIT_SECONDS, min=MIN_BACKOFF_SECONDS)


def _wait(state: RetryCallState) -> float:
    """Jittered exponential backoff, with the server's Retry-After as a floor."""
    delay = _backoff(state)
    error = state.outcome.exception() if state.outcome is not None else None
    if isinstance(error, _Transient) and error.retry_after is not None:
        delay = max(delay, error.retry_after)
    return delay


@dataclass(frozen=True)
class _Fetched:
    path: Path  # the cache entry, which exists once a fetch has succeeded
    data: dict[str, Any] | None  # the parsed body of a JSON request; None for a document


def _modified_time(path: Path) -> float | None:
    """When the file was last written, or None if it does not exist."""
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return None


def _write_atomic(path: Path, body: bytes) -> None:
    """Write `body` to `path` so that a reader sees the old file or the whole new one.

    The bytes go to a temporary file in the same directory first, then `os.replace` swaps it in.
    A failed write leaves no temporary file behind and never creates the cache entry.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with open(descriptor, "wb") as handle:
            handle.write(body)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


# --------------------------------------------------------------------------------------
# Rate limiter
# --------------------------------------------------------------------------------------


# One atomic step: read Redis's own clock, compare it with the earliest time the next request
# may go out, and either grant (and move that time one interval ahead) or say how long to wait.
#
# - The only state is the key itself: that earliest time, in microseconds, stored with PX so an
#   idle bucket disappears.
# - Capacity is one token. Requests are spaced at least one interval apart, so there is no
#   burst after a quiet period (a bigger bucket could send 8 requests at t=0 and 8 more at
#   t=0.99, which is 16 in one second and breaks the SEC's limit).
# - Redis turns a Lua number into an integer reply by truncating it, so the wait comes back in
#   microseconds, never as a fraction of a second.
_TOKEN_BUCKET_SCRIPT = """
local interval = tonumber(ARGV[1])
local ttl_ms = tonumber(ARGV[2])
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000000 + tonumber(clock[2])
local next_free = tonumber(redis.call('GET', KEYS[1]))
if next_free == nil or next_free <= now then
  redis.call('SET', KEYS[1], string.format('%.0f', now + interval), 'PX', ttl_ms)
  return 0
end
return next_free - now
"""


class RedisTokenBucket:
    """Token bucket shared by all workers through Redis.

    Capacity is one token, so grants are at least 1/rate seconds apart.
    """

    def __init__(self, redis: Redis, key: str, rate_per_second: float) -> None:
        if not (math.isfinite(rate_per_second) and rate_per_second > 0):
            raise ValueError(f"rate_per_second must be a positive number, got {rate_per_second!r}")
        self._key = key
        self._interval_us = max(1, round(1_000_000 / rate_per_second))
        # Keep the state until the next grant is due, plus a margin, then let it expire.
        self._ttl_ms = math.ceil(self._interval_us / 1000) + 1000
        self._script = redis.register_script(_TOKEN_BUCKET_SCRIPT)

    async def try_acquire(self) -> float:
        """Return 0.0 if a token was granted, otherwise the seconds to wait."""
        wait_us = await self._script(keys=[self._key], args=[self._interval_us, self._ttl_ms])
        return int(wait_us) / 1_000_000

    async def acquire(self) -> None:
        """Call try_acquire in a loop, sleeping the returned wait, until granted.

        The wait is real time (asyncio.sleep), not the client's injectable `sleep`, because it is
        measured against Redis's clock.
        """
        # The state lives in Redis and is shared with other processes, so there is no in-process
        # Event to wait on; the script says how long to sleep instead.
        while (wait := await self.try_acquire()) > 0:  # noqa: ASYNC110
            await asyncio.sleep(wait)


# --------------------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------------------


class EdgarClient:
    """Async SEC EDGAR client with a shared rate limit, retries and a disk cache."""

    def __init__(
        self,
        *,
        user_agent: str | None,
        redis: Redis,
        cache_dir: Path,
        max_rps: float = 8,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_attempts: int = 5,
    ) -> None:
        # Fail at construction, not on the first request: no UA means the SEC may block us.
        if user_agent is None or not user_agent.strip() or not _EMAIL.search(user_agent):
            raise EdgarConfigError("SEC_USER_AGENT must be set and include a contact email")

        if max_attempts < 1:
            raise ValueError(f"max_attempts must be at least 1, got {max_attempts}")

        self._redis = redis  # owned by the caller; never closed here
        self._bucket = RedisTokenBucket(redis, BUCKET_KEY, max_rps)  # raises on a bad max_rps
        self._cache_dir = cache_dir
        self._clock = clock
        self._sleep = sleep
        self._max_attempts = max_attempts

        # One HTTP client for all requests. The default headers mean every request carries
        # the User-Agent. httpx does not follow redirects by default, which the spec requires.
        self._http = httpx.AsyncClient(
            transport=transport,
            headers={"User-Agent": user_agent},
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the HTTP client only. Redis belongs to the caller."""
        await self._http.aclose()

    async def get_ticker_map(self) -> dict[str, Any]:
        return await self._get_json(_ticker_map_request())

    async def get_submissions(self, cik: int | str) -> dict[str, Any]:
        return await self._get_json(_submissions_request(cik))

    async def get_submissions_page(self, cik: int | str, name: str) -> dict[str, Any]:
        return await self._get_json(_page_request(cik, name))

    async def get_company_facts(self, cik: int | str) -> dict[str, Any]:
        return await self._get_json(_facts_request(cik))

    async def get_filing_document(self, cik: int | str, accession_no: str, filename: str) -> Path:
        """Download a filing document once; return the path of the cached file (exact bytes)."""
        return (await self._fetch(_document_request(cik, accession_no, filename))).path

    async def clear_block(self) -> None:
        """Operator reset of the 403 stop flag, for use once the cause has been fixed."""
        await self._redis.delete(BLOCK_KEY)

    # ----------------------------------------------------------------------------------
    # The request flow (grows layer by layer)
    # ----------------------------------------------------------------------------------

    async def _get_json(self, request: _Request) -> dict[str, Any]:
        data = (await self._fetch(request)).data
        assert data is not None  # a JSON request always carries its parsed body
        return data

    async def _fetch(self, request: _Request) -> _Fetched:
        """The one request flow: cache, then the network, then the cache again.

        Input validation has already happened, when the request was built.
        """
        path = self._cache_dir / request.cache_path
        cached = await self._read_cache(request, path)
        if cached is not None:
            return cached
        if await self._redis.exists(BLOCK_KEY):
            raise EdgarBlocked("SEC access is stopped (edgar:blocked is set); see clear_block()")
        body = await self._send_with_retries(request)
        data = _parse_json_object(body, request.url) if request.is_json else None
        await asyncio.to_thread(_write_atomic, path, body)
        return _Fetched(path, data)

    async def _read_cache(self, request: _Request, path: Path) -> _Fetched | None:
        """A fresh cache entry, or None. Cache hits make no request and take no token."""
        modified = await asyncio.to_thread(_modified_time, path)
        if modified is None:
            return None
        if request.ttl is not None and self._clock() - modified >= request.ttl:
            return None
        if not request.is_json:
            return _Fetched(path, None)
        try:
            body = await asyncio.to_thread(path.read_bytes)
            return _Fetched(path, _parse_json_object(body, request.url))
        except (FileNotFoundError, EdgarError):
            return None  # removed since the stat, or corrupt: treat as a miss and fetch again

    async def _send_with_retries(self, request: _Request) -> bytes:
        """Up to `max_attempts` attempts; only transient failures are retried."""
        retrying = AsyncRetrying(
            stop=stop_after_attempt(self._max_attempts),
            wait=_wait,
            retry=retry_if_exception_type(_Transient),
            sleep=self._sleep,
            reraise=True,
        )
        try:
            return await retrying(self._send, request)
        except _Transient as failure:
            # status_code is the last HTTP status, or None if the last failure was a timeout or
            # transport error, in which case that httpx exception is the __cause__.
            raise EdgarUnavailable(
                f"gave up on {request.url} after {self._max_attempts} attempts: {failure}",
                status_code=failure.status_code,
            ) from failure.__cause__

    async def _send(self, request: _Request) -> bytes:
        """One attempt: take a token, send the request, turn the response into bytes or an error.

        Every real HTTP attempt takes a token, including each retry.
        """
        await self._bucket.acquire()
        timeout = httpx.Timeout(
            connect=CONNECT_TIMEOUT,
            read=request.read_timeout,
            write=WRITE_TIMEOUT,
            pool=POOL_TIMEOUT,
        )
        try:
            response = await self._http.get(request.url, timeout=timeout)
        except httpx.TransportError as exc:  # includes every httpx timeout
            raise _Transient(f"{type(exc).__name__} for {request.url}") from exc
        status = response.status_code
        if status == 200:
            return response.content
        message = f"SEC returned {status} for {request.url}"
        if status == 403:
            raise await self._block(request.url, status, _page_title(response.text))
        if status == 404:
            raise EdgarNotFound(message, status_code=status)
        if status == 429:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            if retry_after is not None and retry_after > MAX_WAIT_SECONDS:
                # Too long to wait here: fail now so the task is retried later.
                raise EdgarUnavailable(message, status_code=status)
            raise _Transient(message, status_code=status, retry_after=retry_after)
        if status >= 500:
            raise _Transient(message, status_code=status)
        # Other 4xx, redirects (never followed) and any other status that is not a 200.
        raise EdgarError(message, status_code=status)

    async def _block(self, url: str, status: int, reason: str | None) -> EdgarBlocked:
        """A 403 usually means a missing User-Agent or a block, and retrying makes a block worse:
        stop every worker, log the alert line, and hand back the error to raise.

        `reason` tells the two apart: the SEC answers both with a 403, under different titles.
        """
        await self._redis.set(BLOCK_KEY, "1", ex=BLOCK_TTL_SECONDS)
        log.error("edgar_blocked", url=url, status=status, reason=reason)
        return EdgarBlocked(
            f"SEC returned {status} for {url} ({reason or 'no reason given'}); SEC work is stopped",
            status_code=status,
        )
