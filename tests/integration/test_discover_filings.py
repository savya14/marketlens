"""discover_filings end to end: real Postgres and Redis, the SEC served from fixtures.

The JPMorgan submissions fixtures (real, trimmed) cover the real shapes. Hand-built payloads cover
the multi-company and failure cases. Each test gets its own migrated database, because the
function opens its own sessions and commits per company. A transport that has no route for a URL
fails the test, so every request a test does not expect is caught.
"""

import json
from collections.abc import AsyncIterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import text
from structlog.testing import capture_logs

from marketlens.core.config import Settings
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarUnavailable
from marketlens.ingestion.filings import (
    DiscoverResult,
    NoCompaniesError,
    companies_without_annual_report,
    discover_filings,
)
from tests.helpers import SecFixtures

USER_AGENT = "MarketLens tests@marketlens.test"
JPM_CIK = "0000019617"
BLOCK_KEY = "edgar:blocked"


def submissions_url(cik: str) -> str:
    return f"https://data.sec.gov/submissions/CIK{cik}.json"


def page_url(name: str) -> str:
    return f"https://data.sec.gov/submissions/{name}"


@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis) -> AsyncIterator[None]:
    """Start every test with an empty Redis, so a 403 stop flag cannot leak into the next test."""
    yield


class FakeSec:
    """Serves bodies by URL, can answer a URL with an error status, and records every request."""

    def __init__(
        self,
        routes: dict[str, bytes] | None = None,
        errors: dict[str, tuple[int, dict[str, str]]] | None = None,
    ) -> None:
        self.routes = routes if routes is not None else {}
        self.errors = errors if errors is not None else {}
        self.urls: list[str] = []
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.urls.append(url)
        if url in self.errors:
            status, headers = self.errors[url]
            return httpx.Response(status, content=b"error page", headers=headers)
        assert url in self.routes, f"unexpected request: {url}"
        return httpx.Response(200, content=self.routes[url])


@pytest.fixture
def make_settings(migrated_database_url: str, redis_url: str, tmp_path: Path) -> Any:
    counter = 0

    def make(**overrides: Any) -> Settings:
        nonlocal counter
        counter += 1
        values: dict[str, Any] = {
            "database_url": migrated_database_url,
            "redis_url": redis_url,
            "sec_user_agent": USER_AGENT,
            "sec_max_rps": 10,
            # A new directory per call, so a second run in one test is not served from the cache.
            "raw_data_dir": tmp_path / f"raw{counter}",
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return make


async def query(database_url: str, statement: str, **params: Any) -> list[tuple[Any, ...]]:
    """Read through a separate connection, so only committed data is visible."""
    engine = create_engine(database_url)
    try:
        async with engine.connect() as connection:
            return [tuple(r) for r in await connection.execute(text(statement), params)]
    finally:
        await engine.dispose()


async def execute(database_url: str, statement: str, **params: Any) -> None:
    engine = create_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(text(statement), params)
    finally:
        await engine.dispose()


async def add_company(database_url: str, cik: str, ticker: str, *, in_universe: bool = True) -> int:
    rows = await query_returning(
        database_url,
        "insert into companies (cik, ticker, in_universe) values (:cik, :ticker, :in_universe) "
        "returning id",
        cik=cik,
        ticker=ticker,
        in_universe=in_universe,
    )
    return int(rows[0][0])


async def query_returning(
    database_url: str, statement: str, **params: Any
) -> list[tuple[Any, ...]]:
    engine = create_engine(database_url)
    try:
        async with engine.begin() as connection:
            return [tuple(r) for r in await connection.execute(text(statement), params)]
    finally:
        await engine.dispose()


# --------------------------------------------------------------------------------------
# Hand-built submissions
# --------------------------------------------------------------------------------------


def filing_row(company: int, sequence: int, **overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "accessionNumber": f"{company:010d}-24-{sequence:06d}",
        "form": "10-K",
        "filingDate": "2024-11-01",
        "acceptanceDateTime": "2024-11-01T20:30:00.000Z",
        "reportDate": "2024-09-28",
        "primaryDocument": "doc.htm",
    }
    values.update(overrides)
    return values


def columns(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    names = ("accessionNumber", "form", "filingDate", "acceptanceDateTime", "reportDate")
    return {name: [r[name] for r in rows] for name in (*names, "primaryDocument")}


def submissions_body(
    rows: list[dict[str, Any]], files: list[dict[str, Any]] | None = None
) -> bytes:
    filings = {"recent": columns(rows), "files": files or []}
    return json.dumps({"cik": "0", "filings": filings}).encode()


def page_body(rows: list[dict[str, Any]]) -> bytes:
    return json.dumps(columns(rows)).encode()


def cik_of(number: int) -> str:
    return f"{number:010d}"


async def three_companies(database_url: str) -> dict[str, int]:
    """AAA, BBB and CCC, with CIKs 1, 2 and 3. They are tried in ticker order."""
    return {
        ticker: await add_company(database_url, cik_of(number), ticker)
        for number, ticker in ((1, "AAA"), (2, "BBB"), (3, "CCC"))
    }


def good_routes() -> dict[str, bytes]:
    return {
        submissions_url(cik_of(number)): submissions_body([filing_row(number, 1)])
        for number in (1, 2, 3)
    }


async def accessions(database_url: str) -> list[str]:
    rows = await query(database_url, "select accession_no from filings order by accession_no")
    return [accession for (accession,) in rows]


# --------------------------------------------------------------------------------------
# The real JPMorgan submissions
# --------------------------------------------------------------------------------------


def jpm_routes(fx: SecFixtures, **extra_pages: bytes) -> dict[str, bytes]:
    routes = {
        submissions_url(JPM_CIK): fx.submissions,
        page_url(fx.page_name): fx.page,
    }
    routes.update({page_url(name): body for name, body in extra_pages.items()})
    return routes


def jpm_pages(fx: SecFixtures) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = fx.json(fx.submissions)["filings"]["files"]
    return files


def expected_wanted(fx: SecFixtures, since: date, *, use_pages: int) -> set[str]:
    """Wanted accession numbers, counted straight from the raw columns and not by the code under
    test: the main file's recent block plus the first `use_pages` extra pages (only the first has
    a fixture)."""
    blocks = [fx.json(fx.submissions)["filings"]["recent"]]
    blocks += [fx.json(fx.page)][:use_pages]
    return {
        accession
        for b in blocks
        for accession, form, filed in zip(
            b["accessionNumber"], b["form"], b["filingDate"], strict=True
        )
        if form in {"10-K", "10-Q", "8-K"} and filed >= since.isoformat()
    }


async def test_first_run_inserts_exactly_the_wanted_filings_with_their_fields(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    fx = sec_fixtures
    company_id = await add_company(migrated_database_url, JPM_CIK, "JPM")
    since = date(2025, 9, 1)
    pages = jpm_pages(fx)
    # Page 001 has a fixture. Page 002 still overlaps the cutoff (its filingTo is within the margin)
    # and is served empty. Page 003 ends too early and has no route, so asking for it fails.
    sec = FakeSec(jpm_routes(fx, **{pages[1]["name"]: page_body([])}))

    result = await discover_filings(make_settings(), since=since, transport=sec.transport)

    expected = expected_wanted(fx, since, use_pages=1)
    assert expected
    assert set(await accessions(migrated_database_url)) == expected
    assert result == DiscoverResult(
        companies=1,
        inserted=len(expected),
        already_known=0,
        amendments_skipped=0,
        pages_fetched=2,
        pages_skipped=1,
        failed=[],
        no_annual_report=[],
    )
    assert sec.urls == [
        submissions_url(JPM_CIK),
        page_url(pages[0]["name"]),
        page_url(pages[1]["name"]),
    ]

    # One row in full: the first 10-Q of the recent block.
    recent = fx.json(fx.submissions)["filings"]["recent"]
    i = recent["form"].index("10-Q")
    accession = recent["accessionNumber"][i]
    (row,) = await query(
        migrated_database_url,
        "select company_id, form_type, filing_date, filed_at, period_of_report, fiscal_year, "
        "fiscal_period, primary_doc_url, raw_path, status, parser_version, parsed_at "
        "from filings where accession_no = :accession",
        accession=accession,
    )
    assert row == (
        company_id,
        "10-Q",
        date.fromisoformat(recent["filingDate"][i]),
        datetime.fromisoformat(recent["acceptanceDateTime"][i]),
        date.fromisoformat(recent["reportDate"][i]),
        None,
        None,
        f"https://www.sec.gov/Archives/edgar/data/19617/{accession.replace('-', '')}/"
        f"{recent['primaryDocument'][i]}",
        None,
        "discovered",
        None,
        None,
    )
    assert row[3].utcoffset() is not None


async def test_pages_that_end_before_the_cutoff_are_never_requested(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    fx = sec_fixtures
    await add_company(migrated_database_url, JPM_CIK, "JPM")
    pages = jpm_pages(fx)
    sec = FakeSec(jpm_routes(fx))  # no route for pages 002 and 003

    result = await discover_filings(
        make_settings(), since=date(2025, 10, 1), transport=sec.transport
    )

    assert sec.urls == [submissions_url(JPM_CIK), page_url(pages[0]["name"])]
    assert (result.pages_fetched, result.pages_skipped) == (1, 2)


async def test_an_earlier_cutoff_fetches_the_older_pages_too(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    fx = sec_fixtures
    await add_company(migrated_database_url, JPM_CIK, "JPM")
    pages = jpm_pages(fx)
    empty = {p["name"]: page_body([]) for p in pages[1:]}
    sec = FakeSec(jpm_routes(fx, **empty))

    result = await discover_filings(
        make_settings(), since=date(2025, 6, 1), transport=sec.transport
    )

    assert sec.urls == [submissions_url(JPM_CIK), *(page_url(p["name"]) for p in pages)]
    assert (result.pages_fetched, result.pages_skipped) == (3, 0)


# --------------------------------------------------------------------------------------
# Running again
# --------------------------------------------------------------------------------------


async def test_a_second_run_inserts_nothing_and_leaves_existing_rows_alone(
    make_settings: Any, migrated_database_url: str
) -> None:
    ids = await three_companies(migrated_database_url)
    sec = FakeSec(good_routes())
    first = await discover_filings(make_settings(), transport=sec.transport)
    assert first.inserted == 3
    # Pretend the download step has moved one filing on; discovery must not reset it.
    await execute(
        migrated_database_url,
        "update filings set status = 'downloaded', raw_path = 'a/b.htm' where company_id = :id",
        id=ids["BBB"],
    )
    before = await query(migrated_database_url, "select * from filings order by id")

    second = await discover_filings(make_settings(), transport=sec.transport)

    assert (second.inserted, second.already_known) == (0, 3)
    assert await query(migrated_database_url, "select * from filings order by id") == before
    assert await query(
        migrated_database_url,
        "select status, raw_path from filings where company_id = :id",
        id=ids["BBB"],
    ) == [("downloaded", "a/b.htm")]


async def test_a_filing_that_appears_between_runs_is_the_only_one_inserted(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    sec = FakeSec({submissions_url(cik_of(1)): submissions_body([filing_row(1, 1)])})
    await discover_filings(make_settings(), transport=sec.transport)
    sec.routes[submissions_url(cik_of(1))] = submissions_body(
        [filing_row(1, 2, form="8-K", filingDate="2024-12-02"), filing_row(1, 1)]
    )

    second = await discover_filings(make_settings(), transport=sec.transport)

    assert (second.inserted, second.already_known) == (1, 1)
    assert await accessions(migrated_database_url) == [
        "0000000001-24-000001",
        "0000000001-24-000002",
    ]


# --------------------------------------------------------------------------------------
# Which companies and which forms
# --------------------------------------------------------------------------------------


async def test_only_companies_in_the_universe_are_read(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    await add_company(migrated_database_url, cik_of(2), "BBB", in_universe=False)
    sec = FakeSec({submissions_url(cik_of(1)): submissions_body([filing_row(1, 1)])})

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert sec.urls == [submissions_url(cik_of(1))]
    assert result.companies == 1


async def test_no_companies_in_the_universe_is_an_error_without_any_request(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(2), "BBB", in_universe=False)
    sec = FakeSec()

    with pytest.raises(NoCompaniesError, match="sync-companies"):
        await discover_filings(make_settings(), transport=sec.transport)

    assert sec.urls == []


async def test_amendments_are_counted_and_not_stored(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    rows = [
        filing_row(1, 1),
        filing_row(1, 2, form="10-K/A"),
        filing_row(1, 3, form="10-Q/A"),
        filing_row(1, 4, form="424B2"),
    ]
    sec = FakeSec({submissions_url(cik_of(1)): submissions_body(rows)})

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert (result.inserted, result.amendments_skipped) == (1, 2)
    assert await accessions(migrated_database_url) == ["0000000001-24-000001"]


async def test_a_filing_stored_under_another_company_is_left_with_that_company(
    make_settings: Any, migrated_database_url: str
) -> None:
    # A filing with co-registrants appears under each company's submissions; the first one to
    # insert it keeps it (a known limitation, recorded in the decision log).
    ids = await three_companies(migrated_database_url)
    shared = "0000000001-24-000001"
    await execute(
        migrated_database_url,
        "insert into filings (company_id, accession_no, form_type, filing_date, filed_at, "
        "primary_doc_url) values (:id, :accession, '10-K', '2024-11-01', "
        "'2024-11-01T20:30:00Z', 'u')",
        id=ids["BBB"],
        accession=shared,
    )
    sec = FakeSec(good_routes())

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert await query(
        migrated_database_url,
        "select company_id from filings where accession_no = :accession",
        accession=shared,
    ) == [(ids["BBB"],)]
    assert (result.inserted, result.already_known) == (2, 1)


# --------------------------------------------------------------------------------------
# Failures: one company is skipped, a block stops everything
# --------------------------------------------------------------------------------------


async def test_a_malformed_row_skips_only_that_company(
    make_settings: Any, migrated_database_url: str
) -> None:
    await three_companies(migrated_database_url)
    routes = good_routes()
    routes[submissions_url(cik_of(2))] = submissions_body(
        [filing_row(2, 1), filing_row(2, 2, accessionNumber="not-an-accession")]
    )
    sec = FakeSec(routes)

    with capture_logs() as logs:
        result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.failed == ["BBB"]
    assert (result.companies, result.inserted) == (2, 2)
    # The run went on to CCC after BBB, and BBB's valid row was not stored either.
    assert sec.urls == [submissions_url(cik_of(n)) for n in (1, 2, 3)]
    assert await accessions(migrated_database_url) == [
        "0000000001-24-000001",
        "0000000003-24-000001",
    ]
    (event,) = [e for e in logs if e["event"] == "filings_discovery_failed"]
    assert (event["ticker"], event["error"], event["log_level"]) == (
        "BBB",
        "SubmissionsError",
        "error",
    )
    assert "not-an-accession" in event["detail"]


async def test_a_company_that_fails_on_a_later_page_leaves_nothing_behind(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    page = {
        "name": "p1.json",
        "filingCount": 1,
        "filingFrom": "2024-01-01",
        "filingTo": "2024-12-31",
    }
    sec = FakeSec(
        {
            submissions_url(cik_of(1)): submissions_body([filing_row(1, 1)], files=[page]),
            page_url("p1.json"): page_body([filing_row(1, 2, filingDate="not a date")]),
        }
    )

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.failed == ["AAA"]
    assert await accessions(migrated_database_url) == []


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (b'{"cik": "0", "filings": {"files": []}}', "no filings.recent"),
        (b'{"cik": "0"}', "no filings.recent"),
        (b'{"cik": "0", "filings": []}', "no filings.recent"),
        (
            json.dumps({"filings": {"recent": columns([]), "files": "pages"}}).encode(),
            "filings.files is not a list",
        ),
    ],
    ids=["no-recent", "no-filings", "filings-not-an-object", "files-not-a-list"],
)
async def test_submissions_in_an_unexpected_shape_skip_that_company(
    body: bytes, problem: str, make_settings: Any, migrated_database_url: str
) -> None:
    await three_companies(migrated_database_url)
    routes = good_routes()
    routes[submissions_url(cik_of(2))] = body
    sec = FakeSec(routes)

    with capture_logs() as logs:
        result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.failed == ["BBB"]
    assert result.companies == 2
    (event,) = [e for e in logs if e["event"] == "filings_discovery_failed"]
    assert event["error"] == "SubmissionsError"
    assert problem in event["detail"]


@pytest.mark.parametrize(
    ("status", "headers", "error"),
    [
        (404, {}, "EdgarNotFound"),
        (429, {"Retry-After": "600"}, "EdgarUnavailable"),  # too long a wait: fails without retries
    ],
    ids=["not-found", "unavailable"],
)
async def test_an_sec_error_for_one_company_skips_only_that_company(
    status: int,
    headers: dict[str, str],
    error: str,
    make_settings: Any,
    migrated_database_url: str,
) -> None:
    await three_companies(migrated_database_url)
    sec = FakeSec(good_routes(), errors={submissions_url(cik_of(2)): (status, headers)})

    with capture_logs() as logs:
        result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.failed == ["BBB"]
    assert (result.companies, result.inserted) == (2, 2)
    assert await accessions(migrated_database_url) == [
        "0000000001-24-000001",
        "0000000003-24-000001",
    ]
    (event,) = [e for e in logs if e["event"] == "filings_discovery_failed"]
    assert (event["ticker"], event["error"]) == ("BBB", error)


async def test_a_block_stops_the_whole_run_and_keeps_the_companies_already_done(
    make_settings: Any, migrated_database_url: str, redis_client: Redis
) -> None:
    await three_companies(migrated_database_url)
    sec = FakeSec(good_routes(), errors={submissions_url(cik_of(2)): (403, {})})

    with pytest.raises(EdgarBlocked):
        await discover_filings(make_settings(), transport=sec.transport)

    assert sec.urls == [submissions_url(cik_of(1)), submissions_url(cik_of(2))]  # CCC never tried
    assert await accessions(migrated_database_url) == ["0000000001-24-000001"]  # AAA committed

    # After the cause is fixed and the stop flag cleared, a rerun resumes where it stopped.
    await redis_client.delete(BLOCK_KEY)
    del sec.errors[submissions_url(cik_of(2))]

    resumed = await discover_filings(make_settings(), transport=sec.transport)

    assert (resumed.inserted, resumed.already_known, resumed.failed) == (2, 1, [])
    assert len(await accessions(migrated_database_url)) == 3


def silent(*numbers: int) -> dict[str, tuple[int, dict[str, str]]]:
    """No answer for these companies; the long Retry-After makes the client give up at once."""
    return {submissions_url(cik_of(number)): (429, {"Retry-After": "600"}) for number in numbers}


async def six_companies(database_url: str) -> dict[str, bytes]:
    for number in range(1, 7):
        await add_company(database_url, cik_of(number), f"C{number}")
    return {
        submissions_url(cik_of(number)): submissions_body([filing_row(number, 1)])
        for number in range(1, 7)
    }


async def test_the_run_stops_when_three_companies_in_a_row_get_no_answer(
    make_settings: Any, migrated_database_url: str
) -> None:
    routes = await six_companies(migrated_database_url)
    sec = FakeSec(routes, errors=silent(2, 3, 4))

    with pytest.raises(EdgarUnavailable):
        await discover_filings(make_settings(), transport=sec.transport)

    assert sec.urls == [submissions_url(cik_of(number)) for number in (1, 2, 3, 4)]
    assert await accessions(migrated_database_url) == ["0000000001-24-000001"]  # C1 is committed


async def test_an_answer_in_between_starts_the_count_again(
    make_settings: Any, migrated_database_url: str
) -> None:
    routes = await six_companies(migrated_database_url)
    # C3 answers with a filing, C6 with an error of its own: both are answers.
    sec = FakeSec(routes, errors=silent(1, 2, 4, 5) | {submissions_url(cik_of(6)): (404, {})})

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.failed == ["C1", "C2", "C4", "C5", "C6"]
    assert result.companies == 1


async def test_a_universe_smaller_than_the_limit_without_any_answer_is_no_success(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    await add_company(migrated_database_url, cik_of(2), "BBB")
    sec = FakeSec({}, errors=silent(1, 2))

    with pytest.raises(EdgarUnavailable):
        await discover_filings(make_settings(), transport=sec.transport)


async def test_a_failed_company_is_picked_up_by_the_next_run(
    make_settings: Any, migrated_database_url: str
) -> None:
    await three_companies(migrated_database_url)
    sec = FakeSec(good_routes(), errors={submissions_url(cik_of(2)): (404, {})})
    first = await discover_filings(make_settings(), transport=sec.transport)
    assert first.failed == ["BBB"]
    del sec.errors[submissions_url(cik_of(2))]

    second = await discover_filings(make_settings(), transport=sec.transport)

    assert (second.inserted, second.already_known, second.failed) == (1, 2, [])
    assert len(await accessions(migrated_database_url)) == 3


# --------------------------------------------------------------------------------------
# Universe companies with no 10-K
# --------------------------------------------------------------------------------------

XOM_CIK = "0002115436"  # ExxonMobil Holdings Corp; the 10-K history is under the old filer


def predecessor_case_rows() -> list[dict[str, Any]]:
    """What the new parent's submissions looked like: a handful of filings and no 10-K."""
    return [
        filing_row(2115436, 1, form="8-K"),
        filing_row(2115436, 2, form="8-K", filingDate="2026-07-30"),
        filing_row(2115436, 3, form="10-Q", filingDate="2026-08-01"),
        filing_row(2115436, 4, form="424B2"),
        filing_row(2115436, 5, form="4"),
    ]


async def test_a_company_with_no_10k_is_flagged_and_logged(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    await add_company(migrated_database_url, XOM_CIK, "XOM")
    sec = FakeSec(
        {
            submissions_url(cik_of(1)): submissions_body([filing_row(1, 1)]),
            submissions_url(XOM_CIK): submissions_body(predecessor_case_rows()),
        }
    )

    with capture_logs() as logs:
        result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.no_annual_report == ["XOM"]
    assert (result.companies, result.inserted, result.failed) == (2, 4, [])
    (event,) = [e for e in logs if e["event"] == "filings_no_annual_report"]
    assert (event["ticker"], event["since"], event["log_level"]) == (
        "XOM",
        "2019-01-01",
        "warning",
    )


async def test_every_company_flagged_is_listed_in_ticker_order(
    make_settings: Any, migrated_database_url: str
) -> None:
    await three_companies(migrated_database_url)
    routes = {
        submissions_url(cik_of(n)): submissions_body([filing_row(n, 1, form="8-K")])
        for n in (1, 2, 3)
    }
    routes[submissions_url(cik_of(2))] = submissions_body([filing_row(2, 1)])  # BBB has a 10-K

    result = await discover_filings(make_settings(), transport=FakeSec(routes).transport)

    assert result.no_annual_report == ["AAA", "CCC"]


@pytest.mark.parametrize(
    "rows",
    [
        [filing_row(1, 1, form="10-K/A"), filing_row(1, 2, form="8-K")],
        [filing_row(1, 1, form="10-K", filingDate="2018-12-31"), filing_row(1, 2, form="10-Q")],
        [filing_row(1, 1, form="8-K")],
        [],
    ],
    ids=["only-an-amendment", "10-K-before-the-cutoff", "no-annual-filing", "no-filings-at-all"],
)
async def test_a_company_without_a_10k_in_range_is_flagged(
    rows: list[dict[str, Any]], make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    sec = FakeSec({submissions_url(cik_of(1)): submissions_body(rows)})

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.no_annual_report == ["AAA"]


async def test_a_10k_filed_on_the_cutoff_day_counts(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    row = filing_row(1, 1, filingDate="2019-01-01")
    sec = FakeSec({submissions_url(cik_of(1)): submissions_body([row])})

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.no_annual_report == []


async def test_a_company_outside_the_universe_is_never_flagged(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, cik_of(1), "AAA")
    await add_company(migrated_database_url, XOM_CIK, "XOM", in_universe=False)
    sec = FakeSec({submissions_url(cik_of(1)): submissions_body([filing_row(1, 1)])})

    result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.no_annual_report == []
    assert sec.urls == [submissions_url(cik_of(1))]  # the inactive company is not even read


async def test_a_company_that_failed_is_reported_as_failed_and_not_as_missing_a_10k(
    make_settings: Any, migrated_database_url: str
) -> None:
    await three_companies(migrated_database_url)
    sec = FakeSec(good_routes(), errors={submissions_url(cik_of(2)): (404, {})})

    with capture_logs() as logs:
        result = await discover_filings(make_settings(), transport=sec.transport)

    assert result.failed == ["BBB"]
    assert result.no_annual_report == []
    assert not [e for e in logs if e["event"] == "filings_no_annual_report"]


async def test_a_rerun_reports_the_same_companies_until_the_cause_is_fixed(
    make_settings: Any, migrated_database_url: str
) -> None:
    await add_company(migrated_database_url, XOM_CIK, "XOM")
    sec = FakeSec({submissions_url(XOM_CIK): submissions_body(predecessor_case_rows())})

    first = await discover_filings(make_settings(), transport=sec.transport)
    second = await discover_filings(make_settings(), transport=sec.transport)

    assert first.no_annual_report == second.no_annual_report == ["XOM"]
    assert (first.inserted, second.inserted) == (
        3,
        0,
    )  # the rows are stored; only the 10-K is missing


async def test_the_check_reads_the_table_with_the_cutoff_it_is_given(
    migrated_database_url: str,
) -> None:
    company_id = await add_company(migrated_database_url, cik_of(1), "AAA")
    await execute(
        migrated_database_url,
        "insert into filings (company_id, accession_no, form_type, filing_date, filed_at, "
        "primary_doc_url) values (:id, '0000000001-19-000001', '10-K', '2019-01-01', "
        "'2019-01-01T12:00:00Z', 'u')",
        id=company_id,
    )
    engine = create_engine(migrated_database_url)
    try:
        async with create_session_factory(engine)() as session:
            on_the_day = await companies_without_annual_report(session, date(2019, 1, 1))
            day_later = await companies_without_annual_report(session, date(2019, 1, 2))
    finally:
        await engine.dispose()

    assert (on_the_day, day_later) == ([], ["AAA"])
