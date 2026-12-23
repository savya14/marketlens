"""EdgarClient behaviour (docs/specs/edgar-client.md).

The SEC is never contacted: responses come from trimmed copies of real SEC payloads in
tests/fixtures/sec/, served through httpx.MockTransport, and the error cases are built here.
Redis is real (the token bucket and the 403 stop flag live there).

Time-based assertions on the rate limiter are lower bounds with slack; retry waits go through
a recording `sleep`, so those tests do not actually wait.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from structlog.testing import capture_logs

from marketlens.ingestion.edgar_client import (
    EdgarBlocked,
    EdgarClient,
    EdgarConfigError,
    EdgarError,
    EdgarNotFound,
    EdgarUnavailable,
)
from tests.helpers import SecFixtures

UA = "MarketLens tests@marketlens.test"
ACCESSION = "0000320193-24-000123"
DOCUMENT_NAME = "sample-20240928.htm"
BLOCK_KEY = "edgar:blocked"

# --------------------------------------------------------------------------------------
# Test doubles for the network and for time
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Reply:
    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    error: type[httpx.TransportError] | None = None


def ok(body: bytes) -> Reply:
    return Reply(200, body)


def fail(status: int, headers: dict[str, str] | None = None) -> Reply:
    return Reply(status, b"error page", headers or {})


def boom(error: type[httpx.TransportError]) -> Reply:
    return Reply(error=error)


class FakeSec:
    """Replays scripted replies in order and records every request it receives.

    `routes` maps a URL to a 200 body and is checked first. A request that no route or script
    entry covers raises AssertionError, so an unexpected network call fails the test.
    """

    def __init__(
        self,
        *script: Reply,
        repeat_last: bool = False,
        routes: dict[str, bytes] | None = None,
    ) -> None:
        self.script = list(script)
        self.repeat_last = repeat_last
        self.routes = routes or {}
        self.requests: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url in self.routes:
            return httpx.Response(200, content=self.routes[url])
        if not self.script:
            raise AssertionError(f"unexpected request: {url}")
        reply = self.script[0] if self.repeat_last and len(self.script) == 1 else self.script.pop(0)
        if reply.error is not None:
            raise reply.error("simulated failure", request=request)
        return httpx.Response(reply.status, content=reply.body, headers=reply.headers)


class Sleeps:
    """Stands in for asyncio.sleep in the retry loop: records the wait and returns at once."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class Clock:
    """A controllable clock that starts at the real time, so file mtimes line up with it."""

    def __init__(self) -> None:
        self.now = time.time()

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


ClientFactory = Callable[..., EdgarClient]


@pytest.fixture
def cache_dir(tmp_path: Path) -> Path:
    return tmp_path / "cache"


@pytest.fixture
def sleeps() -> Sleeps:
    return Sleeps()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest_asyncio.fixture
async def make_client(
    redis_client: Redis, cache_dir: Path, sleeps: Sleeps, clock: Clock
) -> AsyncIterator[ClientFactory]:
    """Build clients wired to a FakeSec. Defaults: a very high rate so the limiter stays out of
    the way, the shared Redis, cache dir, recording sleep and controllable clock."""
    clients: list[EdgarClient] = []

    def make(sec: FakeSec, **overrides: Any) -> EdgarClient:
        kwargs: dict[str, Any] = {
            "user_agent": UA,
            "redis": redis_client,
            "cache_dir": cache_dir,
            "max_rps": 1000,
            "transport": sec.transport,
            "clock": clock,
            "sleep": sleeps,
        }
        kwargs.update(overrides)
        client = EdgarClient(**kwargs)
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()


def cached_files(cache_dir: Path) -> list[Path]:
    return [p for p in cache_dir.rglob("*") if p.is_file()]


# --------------------------------------------------------------------------------------
# The five endpoints, described once so tests can run over all of them
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Endpoint:
    url: str
    body: bytes
    call: Callable[[EdgarClient], Awaitable[Any]]


def document_url(cik: int, accession: str = ACCESSION, filename: str = DOCUMENT_NAME) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{filename}"


def ticker_map(fx: SecFixtures) -> Endpoint:
    return Endpoint(
        "https://www.sec.gov/files/company_tickers.json",
        fx.ticker_map,
        lambda c: c.get_ticker_map(),
    )


def submissions(fx: SecFixtures) -> Endpoint:
    return Endpoint(
        f"https://data.sec.gov/submissions/CIK{fx.cik10}.json",
        fx.submissions,
        lambda c: c.get_submissions(fx.cik),
    )


def submissions_page(fx: SecFixtures) -> Endpoint:
    return Endpoint(
        f"https://data.sec.gov/submissions/{fx.page_name}",
        fx.page,
        lambda c: c.get_submissions_page(fx.cik, fx.page_name),
    )


def company_facts(fx: SecFixtures) -> Endpoint:
    return Endpoint(
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{fx.cik10}.json",
        fx.company_facts,
        lambda c: c.get_company_facts(fx.cik),
    )


def filing_document(fx: SecFixtures) -> Endpoint:
    return Endpoint(
        document_url(fx.cik),
        fx.document,
        lambda c: c.get_filing_document(fx.cik, ACCESSION, DOCUMENT_NAME),
    )


JSON_ENDPOINTS = {
    "ticker_map": ticker_map,
    "submissions": submissions,
    "submissions_page": submissions_page,
    "company_facts": company_facts,
}
ALL_ENDPOINTS = {**JSON_ENDPOINTS, "filing_document": filing_document}

# --------------------------------------------------------------------------------------
# Identity and URLs
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("user_agent", [None, "", "   ", "MarketLens", "MarketLens a@b"])
async def test_missing_or_invalid_user_agent_is_rejected_at_construction(
    redis_client: Redis, cache_dir: Path, user_agent: str | None
) -> None:
    with pytest.raises(EdgarConfigError):
        EdgarClient(user_agent=user_agent, redis=redis_client, cache_dir=cache_dir)


@pytest.mark.parametrize("name", ALL_ENDPOINTS)
async def test_every_request_carries_the_user_agent(
    name: str, make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = ALL_ENDPOINTS[name](sec_fixtures)
    sec = FakeSec(ok(endpoint.body))

    await endpoint.call(make_client(sec))

    assert [r.headers["user-agent"] for r in sec.requests] == [UA]


@pytest.mark.parametrize("name", ALL_ENDPOINTS)
async def test_requests_the_documented_url(
    name: str, make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = ALL_ENDPOINTS[name](sec_fixtures)
    sec = FakeSec(ok(endpoint.body))

    await endpoint.call(make_client(sec))

    assert [str(r.url) for r in sec.requests] == [endpoint.url]


@pytest.mark.parametrize("name", JSON_ENDPOINTS)
async def test_json_endpoints_return_the_parsed_payload(
    name: str, make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = JSON_ENDPOINTS[name](sec_fixtures)
    sec = FakeSec(ok(endpoint.body))

    result = await endpoint.call(make_client(sec))

    assert result == sec_fixtures.json(endpoint.body)


@pytest.mark.parametrize(
    "cik_form",
    [
        pytest.param(lambda cik: cik, id="int"),
        pytest.param(lambda cik: str(cik), id="unpadded-str"),
        pytest.param(lambda cik: f"{cik:010d}", id="padded-str"),
    ],
)
async def test_cik_may_be_given_as_int_or_string(
    cik_form: Callable[[int], int | str], make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = submissions(sec_fixtures)
    sec = FakeSec(ok(endpoint.body))

    await make_client(sec).get_submissions(cik_form(sec_fixtures.cik))

    assert [str(r.url) for r in sec.requests] == [endpoint.url]


async def test_document_is_returned_as_a_path_with_the_exact_bytes(
    make_client: ClientFactory, cache_dir: Path, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(ok(sec_fixtures.document))

    path = await make_client(sec).get_filing_document(sec_fixtures.cik, ACCESSION, DOCUMENT_NAME)

    assert path == cache_dir / sec_fixtures.cik10 / ACCESSION / DOCUMENT_NAME
    assert path.read_bytes() == sec_fixtures.document


# --------------------------------------------------------------------------------------
# Input validation: nothing is requested or written for bad input
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("cik", [-1, "-1", "abc", "", "12 3", "1e3"])
async def test_invalid_cik_is_rejected_before_any_io(
    cik: int | str, make_client: ClientFactory, cache_dir: Path
) -> None:
    sec = FakeSec()
    client = make_client(sec)
    calls: list[Callable[[], Awaitable[Any]]] = [
        lambda: client.get_submissions(cik),
        lambda: client.get_submissions_page(cik, "CIK0000000001-submissions-001.json"),
        lambda: client.get_company_facts(cik),
        lambda: client.get_filing_document(cik, ACCESSION, DOCUMENT_NAME),
    ]

    for call in calls:
        with pytest.raises(ValueError):
            await call()

    assert sec.requests == []
    assert cached_files(cache_dir) == []


@pytest.mark.parametrize(
    "accession",
    ["000032019324000123", "0000320193-24-00012", "abc", "", "0000320193-24-000123/../x"],
)
async def test_invalid_accession_number_is_rejected_before_any_io(
    accession: str, make_client: ClientFactory, cache_dir: Path
) -> None:
    sec = FakeSec()

    with pytest.raises(ValueError):
        await make_client(sec).get_filing_document(320193, accession, DOCUMENT_NAME)

    assert sec.requests == []
    assert cached_files(cache_dir) == []


@pytest.mark.parametrize("filename", ["", "..", "../x.htm", "a/b.htm", "a\\b.htm", "a..b.htm"])
async def test_unsafe_file_names_are_rejected_before_any_io(
    filename: str, make_client: ClientFactory, cache_dir: Path
) -> None:
    sec = FakeSec()
    client = make_client(sec)

    with pytest.raises(ValueError):
        await client.get_filing_document(320193, ACCESSION, filename)
    with pytest.raises(ValueError):
        await client.get_submissions_page(320193, filename)

    assert sec.requests == []
    assert cached_files(cache_dir) == []


# --------------------------------------------------------------------------------------
# Disk cache
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ALL_ENDPOINTS)
async def test_second_call_is_served_from_the_cache(
    name: str, make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = ALL_ENDPOINTS[name](sec_fixtures)
    sec = FakeSec(ok(endpoint.body))  # a second request would hit an empty script and fail
    client = make_client(sec)

    first = await endpoint.call(client)
    second = await endpoint.call(client)

    assert second == first
    assert len(sec.requests) == 1


async def test_cache_survives_a_new_client(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = filing_document(sec_fixtures)
    first = await endpoint.call(make_client(FakeSec(ok(endpoint.body))))
    later_sec = FakeSec()

    second = await endpoint.call(make_client(later_sec))

    assert second == first
    assert later_sec.requests == []


async def test_filing_documents_never_expire(
    make_client: ClientFactory, clock: Clock, sec_fixtures: SecFixtures
) -> None:
    endpoint = filing_document(sec_fixtures)
    sec = FakeSec(ok(endpoint.body))
    client = make_client(sec)
    await endpoint.call(client)

    clock.advance(10 * 365 * 24 * 3600)
    await endpoint.call(client)

    assert len(sec.requests) == 1


@pytest.mark.parametrize(
    ("name", "ttl_seconds"),
    [
        ("submissions", 10 * 60),
        ("submissions_page", 10 * 60),
        ("company_facts", 60 * 60),
        ("ticker_map", 24 * 60 * 60),
    ],
)
async def test_json_cache_entries_expire_after_their_ttl(
    name: str,
    ttl_seconds: int,
    make_client: ClientFactory,
    clock: Clock,
    sec_fixtures: SecFixtures,
) -> None:
    endpoint = JSON_ENDPOINTS[name](sec_fixtures)
    sec = FakeSec(ok(endpoint.body), ok(endpoint.body))
    client = make_client(sec)
    await endpoint.call(client)

    clock.advance(ttl_seconds - 60)
    await endpoint.call(client)
    assert len(sec.requests) == 1, "still fresh a minute before the TTL"

    clock.advance(120)
    await endpoint.call(client)
    assert len(sec.requests) == 2, "stale a minute after the TTL"


@pytest.mark.parametrize("status", [404, 429, 500])
async def test_failed_responses_are_not_cached(
    status: int, make_client: ClientFactory, cache_dir: Path, sec_fixtures: SecFixtures
) -> None:
    endpoint = filing_document(sec_fixtures)
    sec = FakeSec(fail(status), ok(endpoint.body))
    client = make_client(sec, max_attempts=1)

    with pytest.raises(EdgarError):
        await endpoint.call(client)
    assert cached_files(cache_dir) == []

    path = await endpoint.call(client)  # the next call goes back to the network
    assert path.read_bytes() == endpoint.body
    assert len(sec.requests) == 2


async def test_leftover_partial_files_are_not_cache_hits(
    make_client: ClientFactory, cache_dir: Path, sec_fixtures: SecFixtures
) -> None:
    directory = cache_dir / sec_fixtures.cik10 / ACCESSION
    directory.mkdir(parents=True)
    for leftover in (f"{DOCUMENT_NAME}.tmp", f"{DOCUMENT_NAME}.part", f".{DOCUMENT_NAME}.tmp"):
        (directory / leftover).write_bytes(b"<html>half a docum")
    sec = FakeSec(ok(sec_fixtures.document))

    path = await make_client(sec).get_filing_document(sec_fixtures.cik, ACCESSION, DOCUMENT_NAME)

    assert len(sec.requests) == 1
    assert path.read_bytes() == sec_fixtures.document


async def test_different_companies_do_not_share_cache_entries(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    other_cik = sec_fixtures.cik + 1
    other_body = b'{"cik": "other", "filings": {}}'
    sec = FakeSec(
        routes={
            submissions(sec_fixtures).url: sec_fixtures.submissions,
            f"https://data.sec.gov/submissions/CIK{other_cik:010d}.json": other_body,
        }
    )
    client = make_client(sec)

    mine = await client.get_submissions(sec_fixtures.cik)
    theirs = await client.get_submissions(other_cik)

    assert mine == sec_fixtures.json(sec_fixtures.submissions)
    assert theirs == {"cik": "other", "filings": {}}
    assert len(sec.requests) == 2


async def test_same_file_name_in_different_filings_does_not_collide(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    other_accession = "0000320193-23-000106"
    sec = FakeSec(
        routes={
            document_url(sec_fixtures.cik): sec_fixtures.document,
            document_url(sec_fixtures.cik, other_accession): b"<html>another year</html>",
        }
    )
    client = make_client(sec)

    this_year = await client.get_filing_document(sec_fixtures.cik, ACCESSION, DOCUMENT_NAME)
    last_year = await client.get_filing_document(sec_fixtures.cik, other_accession, DOCUMENT_NAME)

    assert this_year != last_year
    assert this_year.read_bytes() == sec_fixtures.document
    assert last_year.read_bytes() == b"<html>another year</html>"


# --------------------------------------------------------------------------------------
# Retries: 429, 5xx, timeouts and transport errors
# --------------------------------------------------------------------------------------

RETRYABLE = [
    pytest.param(fail(429), id="429"),
    pytest.param(fail(500), id="500"),
    pytest.param(fail(502), id="502"),
    pytest.param(fail(503), id="503"),
    pytest.param(fail(504), id="504"),
    pytest.param(boom(httpx.ReadTimeout), id="read-timeout"),
    pytest.param(boom(httpx.ConnectTimeout), id="connect-timeout"),
    pytest.param(boom(httpx.PoolTimeout), id="pool-timeout"),
    pytest.param(boom(httpx.ConnectError), id="connect-error"),
    pytest.param(boom(httpx.RemoteProtocolError), id="remote-protocol-error"),
]


@pytest.mark.parametrize("failure", RETRYABLE)
async def test_transient_failures_are_retried_until_success(
    failure: Reply, make_client: ClientFactory, sleeps: Sleeps, sec_fixtures: SecFixtures
) -> None:
    endpoint = submissions(sec_fixtures)
    sec = FakeSec(failure, failure, ok(endpoint.body))

    result = await endpoint.call(make_client(sec))

    assert result == sec_fixtures.json(endpoint.body)
    assert len(sec.requests) == 3
    assert len(sleeps.calls) == 2
    assert all(wait > 0 for wait in sleeps.calls)


@pytest.mark.parametrize(
    ("failure", "status_code", "cause"),
    [
        pytest.param(fail(429), 429, None, id="429"),
        pytest.param(fail(500), 500, None, id="500"),
        pytest.param(fail(503), 503, None, id="503"),
        pytest.param(boom(httpx.ReadTimeout), None, httpx.TimeoutException, id="read-timeout"),
        pytest.param(boom(httpx.ConnectError), None, httpx.ConnectError, id="connect-error"),
    ],
)
async def test_gives_up_after_five_attempts(
    failure: Reply,
    status_code: int | None,
    cause: type[Exception] | None,
    make_client: ClientFactory,
    sleeps: Sleeps,
    cache_dir: Path,
    sec_fixtures: SecFixtures,
) -> None:
    sec = FakeSec(failure, repeat_last=True)

    with pytest.raises(EdgarUnavailable) as raised:
        await submissions(sec_fixtures).call(make_client(sec))

    assert len(sec.requests) == 5
    assert len(sleeps.calls) == 4
    assert all(0 < wait <= 60 for wait in sleeps.calls)
    assert raised.value.status_code == status_code
    if cause is not None:
        assert isinstance(raised.value.__cause__, cause)
    assert cached_files(cache_dir) == []


async def test_attempt_limit_is_configurable(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(fail(503), repeat_last=True)

    with pytest.raises(EdgarUnavailable):
        await submissions(sec_fixtures).call(make_client(sec, max_attempts=2))

    assert len(sec.requests) == 2


async def test_retry_after_is_a_floor_for_the_wait(
    make_client: ClientFactory, sleeps: Sleeps, sec_fixtures: SecFixtures
) -> None:
    endpoint = submissions(sec_fixtures)
    sec = FakeSec(fail(429, {"Retry-After": "7"}), ok(endpoint.body))

    await endpoint.call(make_client(sec))

    assert len(sec.requests) == 2
    assert sum(sleeps.calls) >= 7


async def test_retry_after_over_a_minute_fails_fast(
    make_client: ClientFactory, sleeps: Sleeps, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(fail(429, {"Retry-After": "600"}), ok(b"{}"))

    with pytest.raises(EdgarUnavailable) as raised:
        await submissions(sec_fixtures).call(make_client(sec))

    assert raised.value.status_code == 429
    assert len(sec.requests) == 1
    assert sleeps.calls == []


async def test_unparsable_retry_after_is_ignored(
    make_client: ClientFactory, sleeps: Sleeps, sec_fixtures: SecFixtures
) -> None:
    endpoint = submissions(sec_fixtures)
    sec = FakeSec(fail(429, {"Retry-After": "soon"}), ok(endpoint.body))

    await endpoint.call(make_client(sec))

    assert len(sec.requests) == 2
    assert len(sleeps.calls) == 1
    assert sleeps.calls[0] > 0


# --------------------------------------------------------------------------------------
# Failures that are not retried
# --------------------------------------------------------------------------------------


async def test_404_raises_not_found_without_retrying(
    make_client: ClientFactory, sleeps: Sleeps, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(fail(404))

    with pytest.raises(EdgarNotFound) as raised:
        await submissions(sec_fixtures).call(make_client(sec))

    assert raised.value.status_code == 404
    assert len(sec.requests) == 1
    assert sleeps.calls == []


@pytest.mark.parametrize("status", [400, 401, 410, 301, 302])
async def test_other_client_errors_and_redirects_are_not_retried_or_followed(
    status: int, make_client: ClientFactory, sleeps: Sleeps, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(fail(status, {"Location": "https://www.sec.gov/elsewhere"}), ok(b"{}"))

    with pytest.raises(EdgarError) as raised:
        await submissions(sec_fixtures).call(make_client(sec))

    assert not isinstance(raised.value, EdgarUnavailable | EdgarNotFound | EdgarBlocked)
    assert raised.value.status_code == status
    assert len(sec.requests) == 1
    assert sleeps.calls == []


# --------------------------------------------------------------------------------------
# 403: stop all SEC work
# --------------------------------------------------------------------------------------


async def test_403_stops_immediately_and_is_not_retryable(
    make_client: ClientFactory, sleeps: Sleeps, cache_dir: Path, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(fail(403), ok(b"{}"))

    with pytest.raises(EdgarBlocked) as raised:
        await submissions(sec_fixtures).call(make_client(sec))

    assert raised.value.status_code == 403
    assert not isinstance(raised.value, EdgarUnavailable)
    assert len(sec.requests) == 1
    assert sleeps.calls == []
    assert cached_files(cache_dir) == []


async def test_403_sets_a_shared_stop_flag_that_expires(
    make_client: ClientFactory, redis_client: Redis, sec_fixtures: SecFixtures
) -> None:
    with pytest.raises(EdgarBlocked):
        await submissions(sec_fixtures).call(make_client(FakeSec(fail(403))))

    assert await redis_client.exists(BLOCK_KEY) == 1
    assert 0 < await redis_client.ttl(BLOCK_KEY) <= 3600


async def test_403_is_logged_as_an_error(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    client = make_client(FakeSec(fail(403)))

    with capture_logs() as logs, pytest.raises(EdgarBlocked):
        await submissions(sec_fixtures).call(client)

    (event,) = [entry for entry in logs if entry["event"] == "edgar_blocked"]
    assert event["log_level"] == "error"
    assert any(sec_fixtures.cik10 in str(value) for value in event.values()), "URL is logged"


@pytest.mark.parametrize(
    ("page", "reason"),
    [
        (
            "<title>SEC | Undeclared Automated Tool</title>",
            "SEC | Undeclared Automated Tool",
        ),
        ("<TITLE>\n Rate &amp;\n threshold </TITLE> from 192.0.2.7", "Rate & threshold"),
        (f"<title>{'x' * 500}</title>", "x" * 100),
        ("<title> </title>", None),
        ("from 192.0.2.7, without a title", None),
        ("", None),
    ],
)
async def test_a_403_gives_the_title_of_the_page_as_its_reason(
    make_client: ClientFactory, sec_fixtures: SecFixtures, page: str, reason: str | None
) -> None:
    client = make_client(FakeSec(Reply(403, page.encode())))

    with capture_logs() as logs, pytest.raises(EdgarBlocked) as raised:
        await submissions(sec_fixtures).call(client)

    (event,) = [entry for entry in logs if entry["event"] == "edgar_blocked"]
    assert event["reason"] == reason
    assert f"({reason or 'no reason given'})" in str(raised.value)
    assert "192.0.2.7" not in f"{raised.value} {event}"


async def test_a_block_stops_every_client_sharing_redis(
    make_client: ClientFactory, make_redis: Callable[[], Redis], sec_fixtures: SecFixtures
) -> None:
    with pytest.raises(EdgarBlocked):
        await submissions(sec_fixtures).call(make_client(FakeSec(fail(403))))
    other_worker_sec = FakeSec()  # any request fails the test
    other_worker = make_client(other_worker_sec, redis=make_redis())

    with pytest.raises(EdgarBlocked):
        await company_facts(sec_fixtures).call(other_worker)

    assert other_worker_sec.requests == []


async def test_cache_hits_still_work_while_blocked(
    make_client: ClientFactory, redis_client: Redis, sec_fixtures: SecFixtures
) -> None:
    endpoint = filing_document(sec_fixtures)
    client = make_client(FakeSec(ok(endpoint.body)))
    cached = await endpoint.call(client)
    await redis_client.set(BLOCK_KEY, "1", ex=3600)

    assert await endpoint.call(client) == cached
    with pytest.raises(EdgarBlocked):
        await company_facts(sec_fixtures).call(client)


async def test_clear_block_restores_service(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = submissions(sec_fixtures)
    sec = FakeSec(fail(403), ok(endpoint.body))
    client = make_client(sec)
    with pytest.raises(EdgarBlocked):
        await endpoint.call(client)

    await client.clear_block()

    assert await endpoint.call(client) == sec_fixtures.json(endpoint.body)
    assert len(sec.requests) == 2


async def test_service_resumes_when_the_stop_flag_expires(
    make_client: ClientFactory, redis_client: Redis, sec_fixtures: SecFixtures
) -> None:
    endpoint = submissions(sec_fixtures)
    sec = FakeSec(ok(endpoint.body))
    client = make_client(sec)
    await redis_client.set(BLOCK_KEY, "1", px=100)
    with pytest.raises(EdgarBlocked):
        await endpoint.call(client)

    await asyncio.sleep(0.25)

    assert await endpoint.call(client) == sec_fixtures.json(endpoint.body)


# --------------------------------------------------------------------------------------
# The rate limiter as seen from the client
# --------------------------------------------------------------------------------------


async def test_every_attempt_takes_a_token_including_retries(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(fail(429), fail(429), ok(sec_fixtures.ticker_map))
    client = make_client(sec, max_rps=5)

    start = time.monotonic()
    await client.get_ticker_map()
    elapsed = time.monotonic() - start

    assert len(sec.requests) == 3
    assert elapsed >= 0.35  # three requests, two gaps of 200 ms


async def test_cache_hits_take_no_token(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    endpoint = filing_document(sec_fixtures)
    client = make_client(FakeSec(ok(endpoint.body)), max_rps=1)
    await endpoint.call(client)

    start = time.monotonic()
    for _ in range(20):
        await endpoint.call(client)

    assert time.monotonic() - start < 3  # throttled at 1 request/second this would take 20 s


async def test_concurrent_requests_share_the_limit(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    accessions = [f"0000320193-24-{i:06d}" for i in range(1, 13)]
    sec = FakeSec(
        routes={document_url(sec_fixtures.cik, a): sec_fixtures.document for a in accessions}
    )
    client = make_client(sec, max_rps=20)

    start = time.monotonic()
    paths = await asyncio.gather(
        *(client.get_filing_document(sec_fixtures.cik, a, DOCUMENT_NAME) for a in accessions)
    )
    elapsed = time.monotonic() - start

    assert len({*paths}) == 12
    assert len(sec.requests) == 12
    assert elapsed >= 0.45  # twelve requests, eleven gaps of 50 ms


async def test_two_clients_share_one_limit(
    make_client: ClientFactory, make_redis: Callable[[], Redis], sec_fixtures: SecFixtures
) -> None:
    # Two workers: separate clients and Redis connections, one global rate.
    accessions = [f"0000320193-24-{i:06d}" for i in range(1, 13)]
    sec = FakeSec(
        routes={document_url(sec_fixtures.cik, a): sec_fixtures.document for a in accessions}
    )
    worker_a = make_client(sec, max_rps=20, redis=make_redis())
    worker_b = make_client(sec, max_rps=20, redis=make_redis())

    start = time.monotonic()
    await asyncio.gather(
        *(worker_a.get_filing_document(sec_fixtures.cik, a, DOCUMENT_NAME) for a in accessions[:6]),
        *(worker_b.get_filing_document(sec_fixtures.cik, a, DOCUMENT_NAME) for a in accessions[6:]),
    )
    elapsed = time.monotonic() - start

    assert len(sec.requests) == 12
    assert elapsed >= 0.45


# --------------------------------------------------------------------------------------
# The SEC's own inconsistencies reach the caller unchanged
#
# The fixtures keep two real quirks on purpose (see tests/fixtures/sec/build_fixtures.py).
# The client returns the parsed JSON as the SEC sent it, so these tests check both the first
# fetch and a second client that is served from the disk cache.
# --------------------------------------------------------------------------------------


async def fetch_then_read_cache(endpoint: Endpoint, make_client: ClientFactory) -> list[Any]:
    """The payload as fetched from the SEC, then as served from the disk cache to a new client."""
    fetched = await endpoint.call(make_client(FakeSec(ok(endpoint.body))))
    cached = await endpoint.call(make_client(FakeSec()))  # no script: any request fails the test
    return [fetched, cached]


async def test_ciks_reach_the_caller_exactly_as_the_sec_sent_them(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    # Submissions has the CIK as a zero-padded string; company facts and the ticker map have an
    # integer. Normalising either one would break callers that compare them.
    for result in await fetch_then_read_cache(submissions(sec_fixtures), make_client):
        assert type(result["cik"]) is str
        assert result["cik"] == sec_fixtures.cik10
    for result in await fetch_then_read_cache(company_facts(sec_fixtures), make_client):
        assert type(result["cik"]) is int
        assert result["cik"] == sec_fixtures.cik
    for result in await fetch_then_read_cache(ticker_map(sec_fixtures), make_client):
        assert {type(entry["cik_str"]) for entry in result.values()} == {int}


async def test_submissions_page_is_returned_as_bare_columns_without_a_wrapper(
    make_client: ClientFactory, sec_fixtures: SecFixtures
) -> None:
    # The main submissions file nests its columns under filings.recent; an extra page does not.
    # The client must not wrap the page to make it look like the main file.
    columns = list(sec_fixtures.json(sec_fixtures.submissions)["filings"]["recent"])
    for result in await fetch_then_read_cache(submissions_page(sec_fixtures), make_client):
        assert "filings" not in result
        assert "recent" not in result
        assert list(result) == columns
        assert result == sec_fixtures.json(sec_fixtures.page)
    main = await submissions(sec_fixtures).call(make_client(FakeSec(ok(sec_fixtures.submissions))))
    assert "recent" in main["filings"]  # and it must not unwrap the main file either
