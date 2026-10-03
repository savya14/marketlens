"""sync_company_master end to end: real Postgres and Redis, the SEC served from fixtures.

Each test gets its own migrated database, because the function opens its own session and commits.
The SEC ticker map comes from the trimmed fixture through httpx.MockTransport, so no test reaches
the SEC; a transport that raises marks the places where no request may happen.
"""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from structlog.testing import capture_logs

from marketlens.core.config import Settings
from marketlens.db.session import create_engine
from marketlens.ingestion.company_master import (
    SyncResult,
    UniverseError,
    UnknownTickerError,
    load_universe,
    resolve_universe,
    sync_company_master,
)
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarConfigError
from tests.conftest import ROOT, SecFixtures

UNIVERSE_FILE = ROOT / "config" / "universe.yaml"
TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
USER_AGENT = "MarketLens tests@marketlens.test"


@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis) -> AsyncIterator[None]:
    """Start every test with an empty Redis, so a 403 stop flag cannot leak into the next test."""
    yield


class FakeSec:
    """Serves the ticker map fixture and records requests. Any other URL fails the test."""

    def __init__(self, ticker_map: bytes, *, status: int = 200) -> None:
        self.requests: list[httpx.Request] = []
        self._ticker_map = ticker_map
        self._status = status
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert str(request.url) == TICKER_MAP_URL, f"unexpected request: {request.url}"
        if self._status != 200:
            return httpx.Response(self._status, content=b"error page")
        return httpx.Response(200, content=self._ticker_map)


def forbidden_transport() -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"no request expected, got {request.url}")

    return httpx.MockTransport(handle)


@pytest.fixture
def make_settings(migrated_database_url: str, redis_url: str, tmp_path: Path) -> Any:
    def make(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "database_url": migrated_database_url,
            "redis_url": redis_url,
            "sec_user_agent": USER_AGENT,
            "sec_max_rps": 10,
            "raw_data_dir": tmp_path / "raw",
            "universe_file": UNIVERSE_FILE,
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return make


async def query(database_url: str, statement: str) -> list[tuple[Any, ...]]:
    """Read through a separate connection, so only committed data is visible."""
    engine = create_engine(database_url)
    try:
        async with engine.connect() as connection:
            return [tuple(row) for row in await connection.execute(text(statement))]
    finally:
        await engine.dispose()


async def execute(database_url: str, statement: str) -> None:
    engine = create_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(text(statement))
    finally:
        await engine.dispose()


COMPANIES = "select cik, ticker, name, sector, in_universe from companies order by ticker"


def write_universe(tmp_path: Path, *tickers: str, sector: str = "Energy") -> Path:
    path = tmp_path / "universe.yaml"
    lines = ["companies:", *(f"  - {{ticker: {t}, sector: {sector}}}" for t in tickers)]
    path.write_text("\n".join(lines) + "\n")
    return path


# --------------------------------------------------------------------------------------
# Success
# --------------------------------------------------------------------------------------


async def test_first_run_stores_the_whole_universe_and_commits(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(sec_fixtures.ticker_map)

    result = await sync_company_master(make_settings(), transport=sec.transport)

    assert result == SyncResult(inserted=50, updated=0, unchanged=0, deactivated=0)
    expected = sorted(
        (c.cik, c.ticker, c.name, c.sector, True)
        for c in resolve_universe(
            load_universe(UNIVERSE_FILE), sec_fixtures.json(sec_fixtures.ticker_map)
        )
    )
    assert sorted(await query(migrated_database_url, COMPANIES)) == expected
    assert ("0000320193", "AAPL", "Apple Inc.", "Information Technology", True) in expected
    assert [r.headers["user-agent"] for r in sec.requests] == [USER_AGENT]


async def test_a_second_run_changes_nothing_and_uses_the_cached_ticker_map(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(sec_fixtures.ticker_map)
    settings = make_settings()
    await sync_company_master(settings, transport=sec.transport)
    before = await query(migrated_database_url, COMPANIES)

    result = await sync_company_master(settings, transport=sec.transport)

    assert result == SyncResult(inserted=0, updated=0, unchanged=50, deactivated=0)
    assert await query(migrated_database_url, COMPANIES) == before
    assert len(sec.requests) == 1


async def test_a_company_dropped_from_the_file_is_deactivated_not_deleted(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    sec = FakeSec(sec_fixtures.ticker_map)
    await sync_company_master(make_settings(), transport=sec.transport)
    smaller = write_universe(tmp_path, "AAPL", "MSFT", sector="Information Technology")

    result = await sync_company_master(
        make_settings(universe_file=smaller), transport=sec.transport
    )

    assert result == SyncResult(inserted=0, updated=0, unchanged=2, deactivated=48)
    assert await query(migrated_database_url, "select count(*) from companies") == [(50,)]
    assert await query(
        migrated_database_url, "select ticker from companies where in_universe order by ticker"
    ) == [("AAPL",), ("MSFT",)]


async def test_the_result_is_logged(make_settings: Any, sec_fixtures: SecFixtures) -> None:
    sec = FakeSec(sec_fixtures.ticker_map)

    with capture_logs() as logs:
        await sync_company_master(make_settings(), transport=sec.transport)

    (event,) = [entry for entry in logs if entry["event"] == "company_master_synced"]
    assert (event["inserted"], event["updated"], event["unchanged"], event["deactivated"]) == (
        50,
        0,
        0,
        0,
    )


# --------------------------------------------------------------------------------------
# Failure: nothing is written, and the cheap checks come before the expensive ones
# --------------------------------------------------------------------------------------


async def test_an_unknown_ticker_changes_nothing(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    await execute(
        migrated_database_url,
        "insert into companies (cik, ticker, in_universe) values ('0000000042', 'OLD', true)",
    )
    universe = write_universe(tmp_path, "AAPL", "ZZZZ")
    sec = FakeSec(sec_fixtures.ticker_map)

    with pytest.raises(UnknownTickerError, match="ZZZZ"):
        await sync_company_master(make_settings(universe_file=universe), transport=sec.transport)

    assert await query(migrated_database_url, "select cik, ticker, in_universe from companies") == [
        ("0000000042", "OLD", True)
    ]


async def test_a_bad_universe_file_fails_before_any_request(
    make_settings: Any, migrated_database_url: str, tmp_path: Path
) -> None:
    settings = make_settings(universe_file=tmp_path / "missing.yaml")

    with pytest.raises(UniverseError):
        await sync_company_master(settings, transport=forbidden_transport())

    assert await query(migrated_database_url, "select count(*) from companies") == [(0,)]


async def test_a_missing_user_agent_fails_before_any_request(
    make_settings: Any, migrated_database_url: str
) -> None:
    settings = make_settings(sec_user_agent=None)

    with pytest.raises(EdgarConfigError):
        await sync_company_master(settings, transport=forbidden_transport())

    assert await query(migrated_database_url, "select count(*) from companies") == [(0,)]


async def test_a_blocked_sec_request_changes_nothing(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(sec_fixtures.ticker_map, status=403)

    with pytest.raises(EdgarBlocked):
        await sync_company_master(make_settings(), transport=sec.transport)

    assert len(sec.requests) == 1
    assert await query(migrated_database_url, "select count(*) from companies") == [(0,)]


async def test_a_database_error_rolls_everything_back(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    # AAPL's ticker already belongs to another company, so its INSERT violates uq_companies_ticker.
    await execute(
        migrated_database_url,
        "insert into companies (cik, ticker, in_universe) values ('0000000001', 'AAPL', false)",
    )
    sec = FakeSec(sec_fixtures.ticker_map)

    with pytest.raises(IntegrityError):
        await sync_company_master(make_settings(), transport=sec.transport)

    assert await query(migrated_database_url, "select cik, ticker from companies") == [
        ("0000000001", "AAPL")
    ]
