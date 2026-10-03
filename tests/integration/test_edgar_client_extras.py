"""EdgarClient behaviour that the spec leaves open or that tests/integration/test_edgar_client.py
does not reach: bad JSON bodies, corrupt cache entries, odd success statuses, per-endpoint
timeouts and constructor arguments.

Same approach as there: the SEC is never contacted (httpx.MockTransport), Redis is real.
"""

import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis

from marketlens.ingestion.edgar_client import EdgarClient, EdgarError, EdgarUnavailable

UA = "MarketLens tests@marketlens.test"
CIK = 19617
CIK10 = f"{CIK:010d}"
ACCESSION = "0000019617-26-000096"

Handler = Callable[[httpx.Request], httpx.Response]
ClientFactory = Callable[..., EdgarClient]


@pytest_asyncio.fixture
async def make_client(redis_client: Redis, tmp_path: Path) -> AsyncIterator[ClientFactory]:
    clients: list[EdgarClient] = []

    def make(handler: Handler, **overrides: Any) -> EdgarClient:
        kwargs: dict[str, Any] = {
            "user_agent": UA,
            "redis": redis_client,
            "cache_dir": tmp_path / "cache",
            "max_rps": 1000,
            "transport": httpx.MockTransport(handler),
        }
        kwargs.update(overrides)
        client = EdgarClient(**kwargs)
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()


def cache_files(tmp_path: Path) -> list[Path]:
    return [p for p in (tmp_path / "cache").rglob("*") if p.is_file()]


def reply(body: bytes, status: int = 200) -> Handler:
    return lambda request: httpx.Response(status, content=body)


# --------------------------------------------------------------------------------------
# A 200 that is not a usable JSON object
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [b"<html>Request Rate Threshold Exceeded</html>", b"", b"[1, 2, 3]", b"null", b'{"half": '],
)
async def test_a_200_that_is_not_a_json_object_is_an_error_and_is_not_cached(
    body: bytes, make_client: ClientFactory, tmp_path: Path
) -> None:
    client = make_client(reply(body))

    with pytest.raises(EdgarError) as raised:
        await client.get_submissions(CIK)

    assert not isinstance(raised.value, EdgarUnavailable)  # not retried: the server did answer
    assert cache_files(tmp_path) == []


async def test_a_bad_body_is_not_served_from_the_cache_next_time(
    make_client: ClientFactory, tmp_path: Path
) -> None:
    bodies = [b"<html>oops</html>", json.dumps({"cik": "0000019617"}).encode()]
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=bodies[len(requests) - 1])

    client = make_client(handler)
    with pytest.raises(EdgarError):
        await client.get_submissions(CIK)

    assert await client.get_submissions(CIK) == {"cik": "0000019617"}
    assert len(requests) == 2


async def test_a_corrupt_cache_entry_is_refetched(
    make_client: ClientFactory, tmp_path: Path
) -> None:
    entry = tmp_path / "cache" / "_json" / "submissions" / f"CIK{CIK10}.json"
    entry.parent.mkdir(parents=True)
    entry.write_bytes(b'{"half of a json fi')  # fresh by mtime, but unusable
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=b'{"cik": "0000019617", "name": "JPMORGAN"}')

    result = await make_client(handler).get_submissions(CIK)

    assert result["name"] == "JPMORGAN"
    assert len(requests) == 1
    assert json.loads(entry.read_bytes())["name"] == "JPMORGAN"  # and the entry is repaired


# --------------------------------------------------------------------------------------
# Success statuses other than 200
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("status", [201, 202, 204, 206])
async def test_only_a_200_counts_as_success(
    status: int, make_client: ClientFactory, tmp_path: Path
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status, content=b'{"cik": "0000019617"}')

    with pytest.raises(EdgarError) as raised:
        await make_client(handler).get_submissions(CIK)

    assert raised.value.status_code == status
    assert len(requests) == 1  # not retried
    assert cache_files(tmp_path) == []  # and not cached


# --------------------------------------------------------------------------------------
# Timeouts: large downloads get a longer read timeout than small JSON
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "read_timeout"),
    [
        pytest.param(lambda c: c.get_submissions(CIK), 30.0, id="submissions"),
        pytest.param(lambda c: c.get_ticker_map(), 30.0, id="ticker-map"),
        pytest.param(lambda c: c.get_company_facts(CIK), 120.0, id="company-facts"),
        pytest.param(
            lambda c: c.get_filing_document(CIK, ACCESSION, "jpm-20251231.htm"),
            120.0,
            id="filing-document",
        ),
    ],
)
async def test_each_endpoint_uses_its_own_read_timeout(
    call: Callable[[EdgarClient], Any], read_timeout: float, make_client: ClientFactory
) -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.extensions["timeout"])
        return httpx.Response(200, content=b"{}")

    await call(make_client(handler))

    (timeouts,) = seen
    assert timeouts["read"] == read_timeout
    assert timeouts["connect"] == 5.0


# --------------------------------------------------------------------------------------
# Lifecycle: `async with`, and who owns what
# --------------------------------------------------------------------------------------


async def test_async_with_closes_the_http_client_but_not_redis(
    redis_client: Redis, tmp_path: Path
) -> None:
    async with EdgarClient(
        user_agent=UA,
        redis=redis_client,
        cache_dir=tmp_path,
        transport=httpx.MockTransport(reply(b'{"cik": "0000019617"}')),
    ) as client:
        assert await client.get_submissions(CIK) == {"cik": "0000019617"}
        assert not client._http.is_closed

    assert client._http.is_closed
    assert await redis_client.ping()  # the caller owns Redis; the client must leave it open


# --------------------------------------------------------------------------------------
# Constructor arguments
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("max_attempts", [0, -1])
async def test_at_least_one_attempt_is_required(
    max_attempts: int, redis_client: Redis, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="max_attempts"):
        EdgarClient(
            user_agent=UA, redis=redis_client, cache_dir=tmp_path, max_attempts=max_attempts
        )


@pytest.mark.parametrize("max_rps", [0, -1, float("nan")])
async def test_a_bad_request_rate_is_rejected_at_construction(
    max_rps: float, redis_client: Redis, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="rate_per_second"):
        EdgarClient(user_agent=UA, redis=redis_client, cache_dir=tmp_path, max_rps=max_rps)
