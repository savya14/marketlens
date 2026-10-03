"""download_filings end to end: real Postgres and Redis, the SEC served by URL from a fake.

Each test gets its own migrated database, because the function commits one filing at a time. The
documents are the non-UTF-8 sample filing, so a decode and re-encode anywhere would show. A URL the
fake has no route for fails the test, so every request a test does not expect is caught.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import text
from structlog.testing import capture_logs

from marketlens.core.config import Settings
from marketlens.db.session import create_engine
from marketlens.ingestion.download import DownloadResult, download_filings
from marketlens.ingestion.edgar_client import EdgarBlocked
from tests.conftest import SecFixtures

USER_AGENT = "MarketLens tests@marketlens.test"
DEFAULT_FILED = datetime(2024, 11, 1, 20, 30, tzinfo=UTC)


@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis) -> AsyncIterator[None]:
    """Start every test with an empty Redis, so a 403 stop flag cannot leak into the next test."""
    yield


# --------------------------------------------------------------------------------------
# The fake SEC
# --------------------------------------------------------------------------------------


class FakeSec:
    """Serves bodies by URL, can answer a URL with an error status, and records every request.

    `delay` holds each reply for that long, which lets requests overlap; `peak` is the most that
    were ever in flight at once. `on_request` runs while a request is in flight.
    """

    def __init__(
        self,
        routes: dict[str, bytes] | None = None,
        errors: dict[str, tuple[int, dict[str, str]]] | None = None,
        *,
        delay: float = 0.0,
        on_request: Callable[[str], Awaitable[None]] | None = None,
    ) -> None:
        self.routes = routes if routes is not None else {}
        self.errors = errors if errors is not None else {}
        self.delay = delay
        self.on_request = on_request
        self.urls: list[str] = []
        self.in_flight = 0
        self.peak = 0
        self.transport = httpx.MockTransport(self._handle)
        self.user_agents: set[str] = set()

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.urls.append(url)
        self.user_agents.add(request.headers["user-agent"])
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.on_request is not None:
                await self.on_request(url)
            if url in self.errors:
                status, headers = self.errors[url]
                return httpx.Response(status, content=b"error page", headers=headers)
            assert url in self.routes, f"unexpected request: {url}"
            return httpx.Response(200, content=self.routes[url])
        finally:
            self.in_flight -= 1


@pytest.fixture
def make_settings(migrated_database_url: str, redis_url: str, tmp_path: Path) -> Any:
    def make(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "database_url": migrated_database_url,
            "redis_url": redis_url,
            "sec_user_agent": USER_AGENT,
            "sec_max_rps": 10,
            "raw_data_dir": tmp_path / "raw",
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return make


# --------------------------------------------------------------------------------------
# Seeding and reading the database
# --------------------------------------------------------------------------------------


async def execute(database_url: str, statement: str, **params: Any) -> list[tuple[Any, ...]]:
    engine = create_engine(database_url)
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), params)
            return [tuple(r) for r in result] if result.returns_rows else []
    finally:
        await engine.dispose()


async def add_company(
    database_url: str, number: int, ticker: str, *, in_universe: bool = True
) -> int:
    rows = await execute(
        database_url,
        "insert into companies (cik, ticker, in_universe) values (:cik, :ticker, :in_universe) "
        "returning id",
        cik=f"{number:010d}",
        ticker=ticker,
        in_universe=in_universe,
    )
    return int(rows[0][0])


def accession(number: int, sequence: int) -> str:
    return f"{number:010d}-24-{sequence:06d}"


def document_url(number: int, sequence: int, name: str = "doc.htm") -> str:
    return (
        f"https://www.sec.gov/Archives/edgar/data/{number}/"
        f"{accession(number, sequence).replace('-', '')}/{name}"
    )


def raw_path(number: int, sequence: int, name: str = "doc.htm") -> str:
    return f"{number:010d}/{accession(number, sequence)}/{name}"


async def add_filing(
    database_url: str,
    company_id: int,
    number: int,
    sequence: int,
    *,
    form: str = "10-K",
    filed: datetime = DEFAULT_FILED,
    status: str = "discovered",
    stored_path: str | None = None,
    error: str | None = None,
    primary_doc_url: str | None = None,
) -> str:
    await execute(
        database_url,
        "insert into filings (company_id, accession_no, form_type, filing_date, filed_at, "
        "primary_doc_url, status, raw_path, error) values (:company_id, :accession, :form, "
        ":filing_date, :filed_at, :url, :status, :raw_path, :error)",
        company_id=company_id,
        accession=accession(number, sequence),
        form=form,
        filing_date=filed.date(),
        filed_at=filed,
        url=primary_doc_url or document_url(number, sequence),
        status=status,
        raw_path=stored_path,
        error=error,
    )
    return accession(number, sequence)


async def states(database_url: str) -> dict[str, tuple[Any, ...]]:
    rows = await execute(
        database_url, "select accession_no, status, raw_path, error from filings order by 1"
    )
    return {a: (status, path, error) for a, status, path, error in rows}


def served(sec_fixtures: SecFixtures, *urls: str) -> dict[str, bytes]:
    return {url: sec_fixtures.document for url in urls}


# --------------------------------------------------------------------------------------
# What is downloaded
# --------------------------------------------------------------------------------------


async def test_default_forms_download_10k_and_10q_and_leave_8k_alone(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1, form="10-K")
    await add_filing(migrated_database_url, company, 1, 2, form="10-Q")
    await add_filing(migrated_database_url, company, 1, 3, form="8-K")
    sec = FakeSec(served(sec_fixtures, document_url(1, 1), document_url(1, 2)))
    settings = make_settings()

    with capture_logs() as logs:
        result = await download_filings(settings, transport=sec.transport)

    size = len(sec_fixtures.document)
    assert result == DownloadResult(
        selected=2, downloaded=2, bytes_downloaded=2 * size, failed=[], remaining=0
    )
    assert sorted(sec.urls) == [document_url(1, 1), document_url(1, 2)]
    assert sec.user_agents == {USER_AGENT}
    assert await states(migrated_database_url) == {
        accession(1, 1): ("downloaded", raw_path(1, 1), None),
        accession(1, 2): ("downloaded", raw_path(1, 2), None),
        accession(1, 3): ("discovered", None, None),
    }
    # The one store: the file sits at RAW_DATA_DIR / raw_path, with the exact bytes.
    stored = settings.raw_data_dir / raw_path(1, 1)
    assert stored.read_bytes() == sec_fixtures.document
    events = [e for e in logs if e["event"] == "filing_downloaded"]
    assert sorted((e["ticker"], e["accession_no"], e["bytes"]) for e in events) == [
        ("AAA", accession(1, 1), size),
        ("AAA", accession(1, 2), size),
    ]


@pytest.mark.parametrize(
    ("forms", "expected"),
    [(("10-K", "10-Q", "8-K"), {1, 2, 3}), (("8-K",), {3}), (("10-Q", "8-K"), {2, 3})],
)
async def test_the_forms_option_chooses_what_is_downloaded(
    forms: tuple[str, ...],
    expected: set[int],
    make_settings: Any,
    migrated_database_url: str,
    sec_fixtures: SecFixtures,
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    for sequence, form in ((1, "10-K"), (2, "10-Q"), (3, "8-K")):
        await add_filing(migrated_database_url, company, 1, sequence, form=form)
    sec = FakeSec(served(sec_fixtures, *(document_url(1, n) for n in expected)))

    result = await download_filings(make_settings(), forms=forms, transport=sec.transport)

    assert result.downloaded == len(expected)
    assert sorted(sec.urls) == sorted(document_url(1, n) for n in expected)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"forms": ()},
        {"forms": ("10-K/A",)},
        {"forms": ("424B2",)},
        {"forms": ("10-k",)},
        {"limit": 0},
        {"concurrency": 0},
    ],
)
async def test_bad_arguments_raise_before_any_work(
    kwargs: dict[str, Any], make_settings: Any, migrated_database_url: str
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1)
    sec = FakeSec()

    with pytest.raises(ValueError):
        await download_filings(make_settings(), transport=sec.transport, **kwargs)

    assert sec.urls == []
    assert (await states(migrated_database_url))[accession(1, 1)][0] == "discovered"


async def test_filings_of_a_company_outside_the_universe_are_never_fetched(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    # The XOM rule: its rows stay in the table as 'discovered' and are never downloaded.
    inside = await add_company(migrated_database_url, 1, "AAA")
    xom = await add_company(migrated_database_url, 2115436, "XOM", in_universe=False)
    await add_filing(migrated_database_url, inside, 1, 1)
    for sequence, form in ((1, "10-K"), (2, "10-Q"), (3, "10-Q")):
        await add_filing(migrated_database_url, xom, 2115436, sequence, form=form)
    sec = FakeSec(served(sec_fixtures, document_url(1, 1)))  # a request for XOM would fail
    settings = make_settings()

    result = await download_filings(settings, transport=sec.transport)

    assert (result.selected, result.downloaded, result.remaining) == (1, 1, 0)
    assert sec.urls == [document_url(1, 1)]
    xom_rows = {a: s for a, s in (await states(migrated_database_url)).items() if "2115436" in a}
    assert set(xom_rows.values()) == {("discovered", None, None)}
    assert not (settings.raw_data_dir / "0002115436").exists()


@pytest.mark.parametrize(
    ("status", "stored_path", "error"),
    [
        ("downloaded", "0000000001/a/doc.htm", None),
        ("parsed", "0000000001/a/doc.htm", None),
        ("indexed", "0000000001/a/doc.htm", None),
        # Failed after the download, in a later step: the document is already on disk.
        ("failed", "0000000001/a/doc.htm", "SomeLaterStepError: could not parse"),
    ],
)
async def test_filings_that_are_past_the_download_are_never_selected(
    status: str,
    stored_path: str,
    error: str | None,
    make_settings: Any,
    migrated_database_url: str,
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(
        migrated_database_url, company, 1, 1, status=status, stored_path=stored_path, error=error
    )
    sec = FakeSec()

    result = await download_filings(make_settings(), transport=sec.transport)

    assert (result.selected, result.remaining) == (0, 0)
    assert sec.urls == []
    assert await states(migrated_database_url) == {accession(1, 1): (status, stored_path, error)}


# --------------------------------------------------------------------------------------
# Running again
# --------------------------------------------------------------------------------------


async def test_a_second_run_makes_no_request_and_changes_nothing(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1)
    await add_filing(migrated_database_url, company, 1, 2, form="10-Q")
    sec = FakeSec(served(sec_fixtures, document_url(1, 1), document_url(1, 2)))
    settings = make_settings()
    await download_filings(settings, transport=sec.transport)
    before = await states(migrated_database_url)
    requests_before = len(sec.urls)

    second = await download_filings(settings, transport=sec.transport)

    assert second == DownloadResult(
        selected=0, downloaded=0, bytes_downloaded=0, failed=[], remaining=0
    )
    assert len(sec.urls) == requests_before
    assert await states(migrated_database_url) == before


async def test_a_file_already_on_disk_is_recorded_without_a_request(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    # A crash between writing the file and committing the row leaves exactly this.
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1)
    settings = make_settings()
    stored = settings.raw_data_dir / raw_path(1, 1)
    stored.parent.mkdir(parents=True)
    stored.write_bytes(sec_fixtures.document)
    sec = FakeSec()

    result = await download_filings(settings, transport=sec.transport)

    assert (result.downloaded, result.bytes_downloaded) == (1, len(sec_fixtures.document))
    assert sec.urls == []
    assert await states(migrated_database_url) == {
        accession(1, 1): ("downloaded", raw_path(1, 1), None)
    }


# --------------------------------------------------------------------------------------
# --limit
# --------------------------------------------------------------------------------------


async def test_limit_takes_the_newest_first_and_the_next_run_continues(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    for sequence in range(1, 6):  # filing 5 is the newest
        filed = datetime(2024, sequence, 15, 12, 0, tzinfo=UTC)
        await add_filing(migrated_database_url, company, 1, sequence, filed=filed)
    sec = FakeSec(served(sec_fixtures, *(document_url(1, n) for n in range(1, 6))))
    settings = make_settings()

    first = await download_filings(settings, limit=2, transport=sec.transport)
    assert (first.selected, first.downloaded, first.remaining) == (2, 2, 3)
    assert sorted(sec.urls) == [document_url(1, 4), document_url(1, 5)]

    second = await download_filings(settings, limit=2, transport=sec.transport)
    assert (second.selected, second.remaining) == (2, 1)
    assert sorted(sec.urls[2:]) == [document_url(1, 2), document_url(1, 3)]

    third = await download_filings(settings, limit=2, transport=sec.transport)
    assert (third.selected, third.remaining) == (1, 0)
    assert sec.urls[4:] == [document_url(1, 1)]


async def test_fresh_filings_come_before_retries_under_a_limit(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    newest = datetime(2024, 12, 1, tzinfo=UTC)
    older = datetime(2024, 3, 1, tzinfo=UTC)
    await add_filing(
        migrated_database_url,
        company,
        1,
        1,
        filed=newest,
        status="failed",
        error="EdgarNotFound: 404",
    )
    await add_filing(migrated_database_url, company, 1, 2, filed=older)
    await add_filing(migrated_database_url, company, 1, 3, filed=older)
    sec = FakeSec(served(sec_fixtures, document_url(1, 2), document_url(1, 3)))

    result = await download_filings(make_settings(), limit=2, transport=sec.transport)

    assert sorted(sec.urls) == [document_url(1, 2), document_url(1, 3)]
    assert (result.selected, result.remaining) == (2, 1)  # the failed one waits its turn
    assert (await states(migrated_database_url))[accession(1, 1)][0] == "failed"


# --------------------------------------------------------------------------------------
# Failures
# --------------------------------------------------------------------------------------


async def test_a_failed_download_is_recorded_with_its_error_and_the_run_goes_on(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    for sequence in (1, 2, 3):
        await add_filing(migrated_database_url, company, 1, sequence)
    sec = FakeSec(
        served(sec_fixtures, document_url(1, 1)),
        errors={
            document_url(1, 2): (404, {}),
            document_url(1, 3): (429, {"Retry-After": "600"}),  # too long to wait: fails at once
        },
    )

    with capture_logs() as logs:
        result = await download_filings(make_settings(), transport=sec.transport)

    assert result.downloaded == 1
    assert result.failed == [accession(1, 2), accession(1, 3)]
    rows = await states(migrated_database_url)
    assert rows[accession(1, 1)] == ("downloaded", raw_path(1, 1), None)
    for sequence, error in ((2, "EdgarNotFound: "), (3, "EdgarUnavailable: ")):
        status, stored, message = rows[accession(1, sequence)]
        assert (status, stored) == ("failed", None)
        assert message.startswith(error) and document_url(1, sequence) in message
    events = [e for e in logs if e["event"] == "filing_download_failed"]
    assert sorted((e["ticker"], e["accession_no"], e["error"]) for e in events) == [
        ("AAA", accession(1, 2), "EdgarNotFound"),
        ("AAA", accession(1, 3), "EdgarUnavailable"),
    ]


async def test_a_rerun_retries_only_the_failed_downloads_and_clears_their_error(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    for sequence in (1, 2, 3):
        await add_filing(migrated_database_url, company, 1, sequence)
    sec = FakeSec(
        served(sec_fixtures, document_url(1, 1)),
        errors={document_url(1, 2): (404, {}), document_url(1, 3): (404, {})},
    )
    settings = make_settings()
    await download_filings(settings, transport=sec.transport)
    sec.urls.clear()
    sec.errors.clear()
    sec.routes.update(served(sec_fixtures, document_url(1, 2), document_url(1, 3)))

    second = await download_filings(settings, transport=sec.transport)

    assert (second.selected, second.downloaded, second.failed) == (2, 2, [])
    assert sorted(sec.urls) == [document_url(1, 2), document_url(1, 3)]  # document 1 not asked for
    assert await states(migrated_database_url) == {
        accession(1, n): ("downloaded", raw_path(1, n), None) for n in (1, 2, 3)
    }


async def test_a_bad_primary_document_url_is_recorded_as_failed_without_a_request(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1)
    base = "https://www.sec.gov/Archives/edgar/data/1/000000000124000002/"
    await add_filing(migrated_database_url, company, 1, 2, primary_doc_url=base)  # no file name
    await add_filing(migrated_database_url, company, 1, 3, primary_doc_url=base + "..")
    sec = FakeSec(served(sec_fixtures, document_url(1, 1)))

    result = await download_filings(make_settings(), transport=sec.transport)

    assert (result.downloaded, result.failed) == (1, [accession(1, 2), accession(1, 3)])
    assert sec.urls == [document_url(1, 1)]
    rows = await states(migrated_database_url)
    for sequence in (2, 3):
        status, stored, message = rows[accession(1, sequence)]
        assert (status, stored) == ("failed", None)
        assert message.startswith("ValueError: ")


@pytest.mark.parametrize("concurrency", [1, 3])
async def test_a_block_stops_the_run_and_marks_nothing_failed(
    concurrency: int, make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    for sequence in (1, 2, 3):  # newest first: 3, 2, 1
        filed = datetime(2024, sequence, 1, tzinfo=UTC)
        await add_filing(migrated_database_url, company, 1, sequence, filed=filed)
    sec = FakeSec(
        served(sec_fixtures, document_url(1, 3), document_url(1, 1)),
        errors={document_url(1, 2): (403, {})},
        delay=0.05,
    )

    with pytest.raises(EdgarBlocked):  # itself, not an ExceptionGroup around it
        await download_filings(make_settings(), concurrency=concurrency, transport=sec.transport)

    rows = await states(migrated_database_url)
    assert {status for status, _, _ in rows.values()} <= {"discovered", "downloaded"}
    assert all(error is None for _, _, error in rows.values())
    assert rows[accession(1, 2)] == ("discovered", None, None)
    if concurrency == 1:  # a deterministic order: 3 is done, 2 is blocked, 1 is never asked for
        assert sec.urls == [document_url(1, 3), document_url(1, 2)]
        assert rows[accession(1, 3)][0] == "downloaded"
        assert rows[accession(1, 1)] == ("discovered", None, None)


async def test_an_unexpected_error_is_not_swallowed_or_recorded_as_a_failed_download(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    # A bug or a full disk is not a property of the filing, so it must stop the run, not be filed
    # away as one more failed download.
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1)

    async def something_breaks(url: str) -> None:
        raise RuntimeError("a bug, not a download failure")

    sec = FakeSec(served(sec_fixtures, document_url(1, 1)), on_request=something_breaks)

    with pytest.raises(ExceptionGroup) as raised:
        await download_filings(make_settings(), transport=sec.transport)

    assert [type(e) for e in raised.value.exceptions] == [RuntimeError]
    assert await states(migrated_database_url) == {accession(1, 1): ("discovered", None, None)}


async def test_a_filing_moved_on_while_downloading_is_not_reset(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    await add_filing(migrated_database_url, company, 1, 1)

    async def another_process_moves_it_on(url: str) -> None:
        await execute(
            migrated_database_url,
            "update filings set status = 'parsed', raw_path = 'moved/on.htm'",
        )

    sec = FakeSec(served(sec_fixtures, document_url(1, 1)), on_request=another_process_moves_it_on)

    result = await download_filings(make_settings(), transport=sec.transport)

    assert (result.selected, result.downloaded, result.failed) == (1, 0, [])
    assert await states(migrated_database_url) == {
        accession(1, 1): ("parsed", "moved/on.htm", None)
    }


# --------------------------------------------------------------------------------------
# Concurrency
# --------------------------------------------------------------------------------------


async def test_downloads_overlap_but_never_exceed_the_concurrency_limit(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    company = await add_company(migrated_database_url, 1, "AAA")
    sequences = range(1, 9)
    for sequence in sequences:
        await add_filing(migrated_database_url, company, 1, sequence)
    sec = FakeSec(served(sec_fixtures, *(document_url(1, n) for n in sequences)), delay=0.4)

    result = await download_filings(make_settings(), concurrency=3, transport=sec.transport)

    assert result.downloaded == 8
    assert 2 <= sec.peak <= 3
