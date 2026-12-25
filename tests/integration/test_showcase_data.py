"""scripts/showcase.py, the data half (spec launch.md 7.2): real Postgres and Redis, and a stand-in
for the SEC. No test sends it a request."""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import text

from marketlens.core.config import Settings
from marketlens.db.session import create_engine
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarClient
from marketlens.ingestion.sections import parse_file
from tests.helpers import ROOT, FilingDocuments, load_facts_fixture, load_script

script = load_script("showcase")

ACCESSION = "0001045810-25-000023"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK0001045810.json"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK0001045810.json"
DOCUMENT = "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000023/nvda.htm"
# A report of the next day.
NEWER = "0001045810-25-000099"
NEWER_DOCUMENT = "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000099/nvda.htm"


def submissions(**changes: Any) -> bytes:
    filing = {
        "accessionNumber": ACCESSION,
        "form": "10-K",
        "filingDate": "2025-02-26",
        "acceptanceDateTime": "2025-02-26T21:48:33.000Z",
        "reportDate": "2025-01-26",
        "primaryDocument": "nvda.htm",
    } | changes
    recent = {name: [value] for name, value in filing.items()}
    return json.dumps({"cik": "1045810", "filings": {"recent": recent, "files": []}}).encode()


@pytest.fixture
def answers(filing_documents: FilingDocuments) -> dict[str, bytes]:
    """What the stand-in says about NVIDIA. An address that is not here gets a 404."""
    return {
        SUBMISSIONS: submissions(),
        DOCUMENT: filing_documents.read("nvda-10k-2025-02-26"),
        FACTS: json.dumps(load_facts_fixture("NVDA")).encode(),
    }


@pytest.fixture
def sec(answers: dict[str, bytes]) -> httpx.MockTransport:
    def answer(request: httpx.Request) -> httpx.Response:
        body = answers.get(str(request.url))
        return httpx.Response(404) if body is None else httpx.Response(200, content=body)

    return httpx.MockTransport(answer)


@pytest_asyncio.fixture
async def settings(
    migrated_database_url: str, redis_url: str, redis_client: Redis, tmp_path: Path
) -> AsyncIterator[Settings]:
    """A database with two companies in the universe, and an empty Redis."""
    settings = Settings(
        _env_file=None,
        database_url=migrated_database_url,
        redis_url=redis_url,
        sec_user_agent="MarketLens tests@marketlens.test",
        sec_max_rps=10,
        raw_data_dir=tmp_path / "raw",
        concept_map_file=ROOT / "config" / "concept_map.yaml",
        splits_file=ROOT / "config" / "splits.yaml",
    )
    await query(
        settings,
        "insert into companies (cik, ticker, in_universe) values "
        "('0001045810', 'NVDA', true), ('0000019617', 'JPM', true) returning id",
    )
    yield settings


async def query(settings: Settings, statement: str) -> list[tuple[Any, ...]]:
    engine = create_engine(str(settings.database_url))
    try:
        async with engine.begin() as connection:
            return [tuple(row) for row in await connection.execute(text(statement))]
    finally:
        await engine.dispose()


async def universe(settings: Settings) -> list[str]:
    rows = await query(settings, "select ticker from companies where in_universe order by ticker")
    return [ticker for (ticker,) in rows]


async def test_a_new_report_arrives_with_its_text_and_its_figures(
    settings: Settings, sec: httpx.MockTransport
) -> None:
    await script.keep_companies(settings, ["NVDA"])
    assert await universe(settings) == ["NVDA"]

    # The stand-in knows nothing about JPM: asking for it would name it here.
    assert await script.bring_up_to_date(settings, ["NVDA"], transport=sec) == []

    assert await query(settings, "select accession_no, parse_status from filings") == [
        (ACCESSION, "ok")
    ]
    [(sections,)] = await query(settings, "select count(*) from filing_sections")
    [(revenue,)] = await query(
        settings, "select count(*) from metrics_resolved where metric = 'revenue'"
    )
    assert sections >= 2
    assert revenue > 0


async def test_a_company_that_the_release_does_not_have_changes_nothing(settings: Settings) -> None:
    with pytest.raises(script.Stopped, match=r"not in the database of v.*: AAPL, MSFT"):
        await script.keep_companies(settings, ["AAPL", "MSFT", "NVDA"])

    assert await universe(settings) == ["JPM", "NVDA"]


# --------------------------------------------------------------------------------------
# Companies that fail
# --------------------------------------------------------------------------------------


async def snapshot(settings: Settings) -> list[tuple[Any, ...]]:
    """What the pages show of NVIDIA: its filings and its figures."""
    return await query(
        settings,
        "select 'filing', accession_no, parse_status, null from filings union all "
        "select 'figure', metric, fiscal_period, value::text from metrics_resolved "
        "order by 1, 2, 3, 4",
    )


BROKEN = {
    "the list": (SUBMISSIONS, None),
    "a day in the list": (SUBMISSIONS, submissions(accessionNumber=NEWER, filingDate="not a day")),
    "the report": (NEWER_DOCUMENT, None),
    "the text of the report": (NEWER_DOCUMENT, b""),
    "the figures": (FACTS, None),
    "the form of the figures": (FACTS, b'{"cik": 1045810}'),
}


@pytest.mark.parametrize("step", BROKEN)
async def test_a_company_that_fails_at_a_step_keeps_all_it_had(
    settings: Settings,
    sec: httpx.MockTransport,
    answers: dict[str, bytes],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    def parse(path: Path, form_type: str) -> Any:
        """The parser reads an empty document as a report without Items; here it refuses it."""
        if not path.read_bytes():
            raise ValueError("no text")
        return parse_file(path, form_type)

    monkeypatch.setattr("marketlens.ingestion.sections.parse_file", parse)
    await script.keep_companies(settings, ["NVDA"])
    assert await script.bring_up_to_date(settings, ["NVDA"], transport=sec) == []
    before = await snapshot(settings)
    answers[SUBMISSIONS] = submissions(accessionNumber=NEWER)
    answers[NEWER_DOCUMENT] = answers[DOCUMENT]
    address, answer = BROKEN[step]
    if answer is None:
        del answers[address]
    else:
        answers[address] = answer
    # A new day: its files are in a new folder, so nothing comes out of the cache.
    today = settings.model_copy(update={"raw_data_dir": settings.raw_data_dir / "next"})

    assert await script.bring_up_to_date(today, ["NVDA"], transport=sec) == ["NVDA"]

    assert "NOT REFRESHED: NVDA" in capsys.readouterr().out
    assert await snapshot(settings) == before
    assert await universe(settings) == ["NVDA"]


async def test_a_day_without_a_new_report_is_a_success(
    settings: Settings, sec: httpx.MockTransport
) -> None:
    await script.keep_companies(settings, ["NVDA"])
    await script.bring_up_to_date(settings, ["NVDA"], transport=sec)
    before = await snapshot(settings)

    assert await script.bring_up_to_date(settings, ["NVDA"], transport=sec) == []

    assert await snapshot(settings) == before


async def with_others(settings: Settings, count: int) -> list[str]:
    """Add companies that the stand-in knows nothing about; return their tickers."""
    others = [f"X{number}" for number in range(count)]
    rows = ", ".join(
        f"('{number:010d}', '{ticker}', true)" for number, ticker in enumerate(others, 1)
    )
    if rows:
        await query(
            settings, f"insert into companies (cik, ticker, in_universe) values {rows} returning id"
        )
    return others


@pytest.mark.parametrize("failing", [0, 1, 5])
async def test_a_few_companies_that_fail_do_not_stop_the_day(
    settings: Settings, sec: httpx.MockTransport, failing: int
) -> None:
    others = await with_others(settings, failing)
    everyone = [*others, "NVDA"]
    await script.keep_companies(settings, everyone)

    assert await script.bring_up_to_date(settings, everyone, transport=sec) == others

    assert await query(settings, "select accession_no from filings") == [(ACCESSION,)]
    assert await universe(settings) == sorted(everyone)


@pytest.mark.parametrize("status", [404, 503])
async def test_more_than_five_companies_that_fail_stop_the_day(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    others = await with_others(settings, 8)
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(status)

    async def no_wait(_: float) -> None:
        pass

    defaults = EdgarClient.__init__.__kwdefaults__
    assert defaults is not None
    monkeypatch.setitem(defaults, "sleep", no_wait)
    await script.keep_companies(settings, others)

    with pytest.raises(
        script.Stopped, match="more than 5 companies failed: X0, X1, X2, X3, X4, X5"
    ):
        await script.bring_up_to_date(settings, others, transport=httpx.MockTransport(answer))

    assert len(set(asked)) == 6  # the others were not even asked about


async def test_a_refusal_by_the_sec_stops_the_day_at_once(settings: Settings) -> None:
    others = await with_others(settings, 3)
    asked: list[str] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(403)

    await script.keep_companies(settings, others)

    with pytest.raises(EdgarBlocked):
        await script.bring_up_to_date(settings, others, transport=httpx.MockTransport(refuse))

    assert len(asked) == 1
