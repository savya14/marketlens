"""sync_company_master end to end: real Postgres and Redis, the SEC served from fixtures.

Each test gets its own migrated database, because the function opens its own session and commits.
The SEC ticker map comes from the trimmed fixture through httpx.MockTransport, so no test reaches
the SEC; a transport that raises marks the places where no request may happen.
"""

import json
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
    PROFILE_COLUMNS,
    ResolvedCompany,
    SyncResult,
    UniverseError,
    UnknownTickerError,
    exchange_of,
    load_universe,
    parse_industry,
    parse_sic,
    resolve_universe,
    sync_company_master,
    with_profile,
)
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarConfigError
from tests.helpers import ROOT, SecFixtures

UNIVERSE_FILE = ROOT / "config" / "universe.yaml"
TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK"
USER_AGENT = "MarketLens tests@marketlens.test"
# One submissions file that suits every company: each universe ticker is listed in it.
UNIVERSE_TICKERS = [entry.ticker for entry in load_universe(UNIVERSE_FILE)]
ORDINARY_SUBMISSIONS = json.dumps(
    {
        "fiscalYearEnd": "1231",
        "sic": "7372",
        "sicDescription": "x",
        "tickers": UNIVERSE_TICKERS,
        "exchanges": ["Nasdaq"] * len(UNIVERSE_TICKERS),
    }
).encode()


@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis) -> AsyncIterator[None]:
    """Start every test with an empty Redis, so a 403 stop flag cannot leak into the next test."""
    yield


class FakeSec:
    """Serves the ticker map fixture and a submissions file per company; records requests.

    `year_ends` maps a CIK to its submissions body (bytes) or an HTTP status (int); a CIK not in it
    gets ORDINARY_SUBMISSIONS. Any other URL fails the test.
    """

    def __init__(
        self,
        ticker_map: bytes,
        *,
        status: int = 200,
        year_ends: dict[str, bytes | int] | None = None,
    ) -> None:
        self.requests: list[httpx.Request] = []
        self._ticker_map = ticker_map
        self._status = status
        self._year_ends = year_ends or {}
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url == TICKER_MAP_URL:
            if self._status != 200:
                return httpx.Response(self._status, content=b"error page")
            return httpx.Response(200, content=self._ticker_map)
        assert url.startswith(SUBMISSIONS_URL), f"unexpected request: {url}"
        cik = url.removeprefix(SUBMISSIONS_URL).removesuffix(".json")
        served = self._year_ends.get(cik, ORDINARY_SUBMISSIONS)
        if isinstance(served, int):
            return httpx.Response(served, content=b"error page")
        return httpx.Response(200, content=served)

    @property
    def map_requests(self) -> list[httpx.Request]:
        return [r for r in self.requests if str(r.url) == TICKER_MAP_URL]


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
        settings = Settings(_env_file=None, **values)
        # Settings refuses more than the SEC's 10 requests a second, and 51 requests at 10 wait 5 s
        # in the real token bucket. The mock transport sends nothing to the SEC, so lift the rate
        # past the validator: the limiter still runs, it just does not wait.
        return settings.model_copy(update={"sec_max_rps": 1000})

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
    assert {r.headers["user-agent"] for r in sec.requests} == {USER_AGENT}
    assert len(sec.requests) == 51  # the ticker map, then one submissions file per company
    assert await query(migrated_database_url, "select distinct fiscal_year_end from companies") == [
        ("1231",)
    ]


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
    assert (
        len(sec.requests) == 51
    )  # the second run reads the ticker map and 50 files from the cache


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


# --------------------------------------------------------------------------------------
# The fiscal year end from the submissions file (spec xbrl-facts.md 7.5)
# --------------------------------------------------------------------------------------

AAPL_CIK = "0000320193"
MSFT_CIK = "0000789019"
YEAR_ENDS = "select ticker, fiscal_year_end from companies order by 1"


def small_universe(tmp_path: Path) -> Path:
    """Two companies, so a test does not wait for 50 rate-limited requests."""
    return write_universe(tmp_path, "AAPL", "MSFT", sector="Information Technology")


async def test_each_companys_year_end_comes_from_its_submissions_file(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    sec = FakeSec(
        sec_fixtures.ticker_map,
        year_ends={AAPL_CIK: b'{"fiscalYearEnd": "0930"}', MSFT_CIK: b'{"fiscalYearEnd": "0630"}'},
    )

    await sync_company_master(make_settings(), transport=sec.transport)

    stored = dict(await query(migrated_database_url, YEAR_ENDS))
    assert (stored["AAPL"], stored["MSFT"]) == ("0930", "0630")


@pytest.mark.parametrize(
    "served",
    [
        404,
        500,
        b'{"fiscalYearEnd": null}',
        b'{"fiscalYearEnd": "9999"}',
        b'{"fiscalYearEnd": "1332"}',
        b'{"fiscalYearEnd": "0230"}',
        b'{"fiscalYearEnd": 1231}',
        b'{"name": "no year end"}',
    ],
)
async def test_a_missing_or_odd_year_end_leaves_null_and_the_sync_still_succeeds(
    make_settings: Any,
    migrated_database_url: str,
    sec_fixtures: SecFixtures,
    tmp_path: Path,
    served: bytes | int,
) -> None:
    sec = FakeSec(sec_fixtures.ticker_map, year_ends={AAPL_CIK: served})

    with capture_logs() as logs:
        result = await sync_company_master(
            make_settings(universe_file=small_universe(tmp_path)), transport=sec.transport
        )

    assert result.inserted == 2
    assert await query(migrated_database_url, YEAR_ENDS) == [("AAPL", None), ("MSFT", "1231")]
    assert [e["ticker"] for e in logs if e["event"].startswith("company_profile_")] == ["AAPL"]


async def test_a_year_end_already_stored_is_not_cleared_when_the_file_is_missing_later(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    universe = small_universe(tmp_path)
    first = FakeSec(sec_fixtures.ticker_map, year_ends={AAPL_CIK: b'{"fiscalYearEnd": "0930"}'})
    await sync_company_master(make_settings(universe_file=universe), transport=first.transport)
    # A new cache directory, so the second run asks again, and AAPL's file is gone.
    again = make_settings(universe_file=universe, raw_data_dir=tmp_path / "raw2")

    second = FakeSec(sec_fixtures.ticker_map, year_ends={AAPL_CIK: 404})
    await sync_company_master(again, transport=second.transport)

    assert await query(migrated_database_url, YEAR_ENDS) == [("AAPL", "0930"), ("MSFT", "1231")]


async def test_a_block_while_reading_submissions_changes_nothing(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    sec = FakeSec(sec_fixtures.ticker_map, year_ends={AAPL_CIK: 403})

    with pytest.raises(EdgarBlocked):
        await sync_company_master(
            make_settings(universe_file=small_universe(tmp_path)), transport=sec.transport
        )

    assert await query(migrated_database_url, "select count(*) from companies") == [(0,)]


def test_parse_fiscal_year_end_accepts_only_a_real_month_and_day() -> None:
    from marketlens.ingestion.company_master import parse_fiscal_year_end

    good = ("0930", "1231", "0229", "0101")
    bad = ("0230", "1301", "0000", "930", "09301", None, 930, "")
    assert [parse_fiscal_year_end(v) for v in good] == list(good)
    assert [parse_fiscal_year_end(v) for v in bad] == [None] * len(bad)


# --------------------------------------------------------------------------------------
# SIC, industry and exchange from the same file (spec web-pages.md 4)
# --------------------------------------------------------------------------------------

PROFILES = "select ticker, sic, industry, exchange from companies order by 1"


async def test_the_profile_comes_from_the_submissions_file_and_is_never_cleared(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    universe = small_universe(tmp_path)
    apple = {
        "fiscalYearEnd": "0930",
        "sic": "3571",
        "sicDescription": "Electronic  Computers",
        "tickers": ["AAPL-PA", "AAPL"],
        "exchanges": ["OTC", "Nasdaq"],
    }
    first = FakeSec(sec_fixtures.ticker_map, year_ends={AAPL_CIK: json.dumps(apple).encode()})
    await sync_company_master(make_settings(universe_file=universe), transport=first.transport)

    stored = [("AAPL", "3571", "Electronic Computers", "Nasdaq"), ("MSFT", "7372", "x", "Nasdaq")]
    assert await query(migrated_database_url, PROFILES) == stored

    # A new cache directory, so the second run asks again, and AAPL's file has nothing to say.
    again = make_settings(universe_file=universe, raw_data_dir=tmp_path / "raw2")
    second = FakeSec(sec_fixtures.ticker_map, year_ends={AAPL_CIK: b"{}"})
    with capture_logs() as logs:
        result = await sync_company_master(again, transport=second.transport)

    assert (result.updated, result.unchanged) == (0, 2)
    assert await query(migrated_database_url, PROFILES) == stored
    (incomplete,) = [e for e in logs if e["event"] == "company_profile_incomplete"]
    assert (incomplete["ticker"], incomplete["missing"]) == ("AAPL", list(PROFILE_COLUMNS))


def test_the_profile_of_the_real_submissions_fixture(sec_fixtures: SecFixtures) -> None:
    jpm = ResolvedCompany(cik="0000019617", ticker="JPM", name="JPM", sector="Financials")

    profiled = with_profile(jpm, sec_fixtures.json(sec_fixtures.submissions))

    assert (profiled.sic, profiled.industry) == ("6021", "National Commercial Banks")
    assert (profiled.exchange, profiled.fiscal_year_end) == ("NYSE", "1231")


@pytest.mark.parametrize("value", ["367", "36745", "36a4", "", None, 3674])
def test_a_sic_that_is_not_four_digits_is_none(value: object) -> None:
    assert parse_sic(value) is None


@pytest.mark.parametrize("value", ["", "  ", None, 7])
def test_an_industry_without_text_is_none(value: object) -> None:
    assert parse_industry(value) is None


@pytest.mark.parametrize(
    "submissions",
    [
        pytest.param({}, id="no lists"),
        pytest.param({"tickers": ["A"], "exchanges": None}, id="not a list"),
        pytest.param({"tickers": ["A", "B"], "exchanges": ["NYSE"]}, id="different lengths"),
        pytest.param({"tickers": ["B"], "exchanges": ["NYSE"]}, id="our ticker is not there"),
        pytest.param({"tickers": ["A"], "exchanges": [None]}, id="no exchange for it"),
        pytest.param({"tickers": ["A"], "exchanges": [""]}, id="an empty one"),
    ],
)
def test_an_exchange_that_cannot_be_matched_to_the_ticker_is_none(
    submissions: dict[str, Any],
) -> None:
    assert exchange_of("A", submissions) is None
