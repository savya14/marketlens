"""Connections, readiness and the rate limit (spec read-api.md 4 and 5.1), on real services."""

import asyncio
from collections.abc import AsyncIterator, Callable
from ipaddress import ip_address
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastapi import APIRouter, Depends, Request
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from structlog.testing import capture_logs

from marketlens.api import main, rate_limit
from marketlens.api.deps import close_clients, engine_for, redis_for
from marketlens.api.lookups import companies_by_ticker, company_by_ticker
from marketlens.api.main import create_app
from marketlens.api.problems import ProblemError
from marketlens.api.rate_limit import (
    client_ip,
    give_back_token,
    limit_public_reads,
    take_token,
)
from marketlens.core.config import Settings, get_settings
from marketlens.db.models import Company
from marketlens.db.session import create_session_factory

NOTHING_LISTENS = "127.0.0.1:1"


@pytest_asyncio.fixture(autouse=True)
async def clean_clients(redis_client: Redis) -> AsyncIterator[None]:
    yield
    await close_clients()


@pytest.fixture
def make_settings(database_url: str, redis_url: str) -> Callable[..., Settings]:
    def make(**overrides: Any) -> Settings:
        values = {"database_url": database_url, "redis_url": redis_url, **overrides}
        return Settings(_env_file=None, **values)

    return make


def client_for(settings: Settings) -> httpx.AsyncClient:
    """The app with limited routes, so the limiter is tested apart from any endpoint.

    `/limited` answers 200 and `/limited/<status>` raises a problem with that status.
    """
    app = create_app()
    router = APIRouter(dependencies=[Depends(limit_public_reads)])

    @router.get("/limited")
    async def limited() -> str:
        return "ok"

    @router.get("/limited/{status}")
    async def refused(status: int) -> None:
        raise ProblemError(status, "Refused", "by the test")

    app.include_router(router)
    app.dependency_overrides[get_settings] = lambda: settings
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


# --------------------------------------------------------------------------------------
# One engine and one Redis client per process
# --------------------------------------------------------------------------------------


async def test_a_url_has_one_engine_and_one_client_until_they_are_closed(
    make_settings: Callable[..., Settings],
) -> None:
    settings, same = make_settings(), make_settings()
    engine, redis = engine_for(settings), redis_for(settings)

    assert engine_for(same) is engine and redis_for(same) is redis
    other = make_settings(database_url=f"postgresql+asyncpg://a:b@{NOTHING_LISTENS}/x")
    assert engine_for(other) is not engine and redis_for(other) is redis

    await close_clients()

    assert engine_for(settings) is not engine and redis_for(settings) is not redis


async def test_requests_reuse_pooled_connections(make_settings: Callable[..., Settings]) -> None:
    settings = make_settings()
    async with client_for(settings) as client:
        for _ in range(5):
            assert (await client.get("/ready")).status_code == 200

    assert engine_for(settings).pool.status().count("Connections in pool: 1") == 1


# --------------------------------------------------------------------------------------
# /ready
# --------------------------------------------------------------------------------------


async def test_ready_when_both_answer(make_settings: Callable[..., Settings]) -> None:
    async with client_for(make_settings()) as client:
        response = await client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"postgres": "ok", "redis": "ok"}}


@pytest.mark.parametrize("down", [["postgres"], ["redis"], ["postgres", "redis"]])
async def test_not_ready_names_what_does_not_answer(
    make_settings: Callable[..., Settings], down: list[str]
) -> None:
    urls = {
        "postgres": {"database_url": f"postgresql+asyncpg://a:b@{NOTHING_LISTENS}/x"},
        "redis": {"redis_url": f"redis://{NOTHING_LISTENS}/0"},
    }
    overrides = {k: v for name in down for k, v in urls[name].items()}
    async with client_for(make_settings(**overrides)) as client:
        response = await client.get("/ready")
        alive = await client.get("/health")

    body = response.json()
    assert response.status_code == 503 and alive.status_code == 200
    assert response.headers["content-type"] == "application/problem+json"
    assert body["failed"] == down and all(name in body["detail"] for name in down)


async def test_a_check_that_hangs_is_a_failed_check(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def hang(settings: Settings) -> None:
        await asyncio.sleep(60)

    monkeypatch.setattr(main, "check_postgres", hang)
    monkeypatch.setattr(main, "READY_TIMEOUT_SECONDS", 0.05)

    assert await main.failed_checks(make_settings()) == ["postgres"]


# --------------------------------------------------------------------------------------
# The rate limit
# --------------------------------------------------------------------------------------


async def test_a_bucket_holds_a_minute_of_requests_then_says_how_long_to_wait(
    redis_client: Redis,
) -> None:
    waits = [await take_token(redis_client, "1.1.1.1", 3) for _ in range(5)]

    assert waits[:3] == [0, 0, 0]
    assert all(19 <= wait <= 20 for wait in waits[3:])  # three a minute: one every 20 s
    assert await take_token(redis_client, "2.2.2.2", 3) == 0  # another address, another bucket
    (key,) = await redis_client.keys("*1.1.1.1")
    assert 0 < await redis_client.pttl(key) <= 60_000  # an idle bucket disappears


async def test_a_bucket_refills_with_time(redis_client: Redis) -> None:
    per_minute = 1200  # one token every 50 ms
    while await take_token(redis_client, "1.1.1.1", per_minute) == 0:
        pass

    await asyncio.sleep(0.12)

    assert await take_token(redis_client, "1.1.1.1", per_minute) == 0


async def test_concurrent_requests_cannot_take_more_than_the_bucket_holds(
    redis_client: Redis,
) -> None:
    waits = await asyncio.gather(*(take_token(redis_client, "1.1.1.1", 5) for _ in range(20)))

    assert waits.count(0) == 5


async def test_over_the_limit_is_a_429_problem_with_retry_after(
    make_settings: Callable[..., Settings],
) -> None:
    async with client_for(make_settings(public_rate_limit_per_minute=2)) as client:
        codes = [(await client.get("/limited")).status_code for _ in range(2)]
        refused = await client.get("/limited")
        unlimited = [(await client.get(path)).status_code for path in ("/health", "/ready")]

    assert codes == [200, 200] and unlimited == [200, 200]
    assert refused.status_code == 429
    assert refused.headers["content-type"] == "application/problem+json"
    assert 1 <= int(refused.headers["retry-after"]) <= 30
    assert "2 requests a minute" in refused.json()["detail"]


async def test_without_redis_requests_go_through_and_it_is_logged(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(redis_url=f"redis://{NOTHING_LISTENS}/0")
    async with client_for(settings) as client:
        with capture_logs() as logs:
            response = await client.get("/limited")

    assert response.status_code == 200
    assert [e["event"] for e in logs] == ["rate_limit_unavailable"]


CADDY = ip_address("10.0.0.1")


def request_from(peer: str | None, *forwarded: str) -> Request:
    """A request over a connection from `peer`, with one X-Forwarded-For header per value."""
    return Request(
        {
            "type": "http",
            "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded],
            "client": (peer, 5000) if peer else None,
        }
    )


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        pytest.param("10.0.0.1", ["9.9.9.9"], "9.9.9.9", id="caddy names the client"),
        pytest.param("10.0.0.1", [" 2001:DB8::1 "], "2001:db8::1", id="ipv6, one spelling"),
        pytest.param("10.0.0.2", ["9.9.9.9"], "10.0.0.2", id="a neighbour is not caddy"),
        pytest.param("10.0.0.1", ["1.1.1.1, 9.9.9.9"], "9.9.9.9", id="only the last is caddy's"),
        pytest.param("10.0.0.1", ["1.1.1.1", "9.9.9.9"], "9.9.9.9", id="the last of two headers"),
        pytest.param("10.0.0.1", [], "10.0.0.1", id="no header"),
        pytest.param("10.0.0.1", [""], "10.0.0.1", id="an empty header"),
        pytest.param("10.0.0.1", ["9.9.9.9, x"], "10.0.0.1", id="not an address"),
        pytest.param("testclient", ["9.9.9.9"], "testclient", id="a peer without an address"),
        pytest.param(None, ["9.9.9.9"], "unknown", id="no peer"),
    ],
)
def test_the_address_comes_from_the_header_only_when_caddy_wrote_it(
    peer: str | None, forwarded: list[str], expected: str
) -> None:
    assert client_ip(request_from(peer, *forwarded), (CADDY,)) == expected


def test_without_a_trusted_proxy_the_header_is_never_read() -> None:
    assert client_ip(request_from("10.0.0.1", "9.9.9.9"), ()) == "10.0.0.1"
    assert rate_limit.KEY_PREFIX.startswith("marketlens:")


async def test_clients_behind_the_trusted_proxy_have_their_own_buckets(
    make_settings: Callable[..., Settings],
) -> None:
    """httpx's ASGI transport connects from 127.0.0.1, which plays Caddy here."""

    async def codes(settings: Settings) -> list[int]:
        async with client_for(settings) as client:
            return [
                (await client.get("/limited", headers={"X-Forwarded-For": ip})).status_code
                for ip in ("1.1.1.1", "1.1.1.1", "2.2.2.2")
            ]

    trusting = make_settings(public_rate_limit_per_minute=1, trusted_proxy_ips="127.0.0.1")

    assert await codes(trusting) == [200, 429, 200]
    assert await codes(make_settings(public_rate_limit_per_minute=1)) == [200, 429, 429]


async def test_the_web_server_has_a_larger_bucket_of_its_own(
    make_settings: Callable[..., Settings],
) -> None:
    """The test client connects from 127.0.0.1, which plays the web container here."""
    settings = make_settings(
        public_rate_limit_per_minute=1, web_rate_limit_per_minute=3, web_server_ips="127.0.0.1"
    )

    async with client_for(settings) as client:
        codes = [(await client.get("/limited")).status_code for _ in range(4)]

    assert codes == [200, 200, 200, 429]


async def test_a_visitor_behind_caddy_cannot_claim_to_be_the_web_server(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(
        public_rate_limit_per_minute=1,
        web_rate_limit_per_minute=100,
        trusted_proxy_ips="127.0.0.1",
        web_server_ips="10.9.9.9",
    )

    async with client_for(settings) as client:
        claim = {"X-Forwarded-For": "10.9.9.9"}
        codes = [(await client.get("/limited", headers=claim)).status_code for _ in range(2)]

    assert codes == [200, 429]


async def test_a_token_given_back_can_be_taken_again_and_never_adds_to_a_full_bucket(
    redis_client: Redis,
) -> None:
    await give_back_token(redis_client, "1.1.1.1")
    assert await redis_client.keys("*1.1.1.1") == []  # no bucket is made: none means a full one

    assert await take_token(redis_client, "1.1.1.1", 3) == 0
    for _ in range(5):
        await give_back_token(redis_client, "1.1.1.1")
    waits = [await take_token(redis_client, "1.1.1.1", 3) for _ in range(4)]

    assert waits[:3] == [0, 0, 0] and waits[3] > 0
    (key,) = await redis_client.keys("*1.1.1.1")
    assert 0 < await redis_client.pttl(key) <= 60_000


async def test_only_a_404_for_the_web_server_is_not_counted(
    make_settings: Callable[..., Settings],
) -> None:
    """Made-up accession numbers must not use up the bucket that everybody's pages share."""
    settings = make_settings(web_rate_limit_per_minute=2, web_server_ips="127.0.0.1")

    async def codes(client: httpx.AsyncClient, *paths: str) -> list[int]:
        return [(await client.get(path)).status_code for path in paths]

    async with client_for(settings) as client:
        assert await codes(client, *["/limited/404"] * 5) == [404] * 5
        # Another error costs a token, as an answer does, and then the bucket is empty: a 404 is
        # refused like the rest, and a refusal gives nothing back.
        assert await codes(client, "/limited/400", "/limited") == [400, 200]
        assert await codes(client, "/limited/404", "/limited") == [429, 429]


async def test_a_visitors_own_404_is_counted_whatever_the_headers_say(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(
        public_rate_limit_per_minute=2, trusted_proxy_ips="127.0.0.1", web_server_ips="10.9.9.9"
    )

    async with client_for(settings) as client:
        claim = {"X-Forwarded-For": "10.9.9.9"}
        codes = [(await client.get("/limited/404", headers=claim)).status_code for _ in range(3)]

    assert codes == [404, 404, 429]


async def test_a_404_stays_a_404_when_the_token_cannot_be_given_back(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def lost(redis: Redis, address: str) -> None:
        raise RedisConnectionError("gone")

    monkeypatch.setattr(rate_limit, "give_back_token", lost)
    async with client_for(make_settings(web_server_ips="127.0.0.1")) as client:
        with capture_logs() as logs:
            response = await client.get("/limited/404")

    assert response.status_code == 404
    assert [e["event"] for e in logs] == ["rate_limit_unavailable"]


# --------------------------------------------------------------------------------------
# Looking a company up
# --------------------------------------------------------------------------------------


async def test_tickers_are_found_in_any_case_in_order_and_only_in_the_universe(
    make_settings: Callable[..., Settings], migrated_database_url: str
) -> None:
    settings = make_settings(database_url=migrated_database_url)
    async with create_session_factory(engine_for(settings))() as session:
        for i, (ticker, inside) in enumerate({"AAPL": True, "MSFT": True, "OUT": False}.items()):
            session.add(Company(cik=f"{i:010d}", ticker=ticker, in_universe=inside))
        await session.flush()

        found = await companies_by_ticker(session, ["msft", " Aapl "])

        assert [company.ticker for company in found] == ["MSFT", "AAPL"]
        assert (await company_by_ticker(session, "aapl")).ticker == "AAPL"
        for bad in ("OUT", "zzz", "", "A\x00", "x" * 5000):
            with pytest.raises(ProblemError) as raised:
                await companies_by_ticker(session, ["AAPL", bad])
            assert raised.value.status == 404 and "AAPL" not in raised.value.detail
            assert repr(bad.upper()[:20]) in raised.value.detail
