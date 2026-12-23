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
from marketlens.core.errors import MarketLensError
from marketlens.db.session import create_engine
from tests.helpers import ROOT, FilingDocuments, load_facts_fixture, load_script

script = load_script("showcase")

ACCESSION = "0001045810-25-000023"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK0001045810.json"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK0001045810.json"
DOCUMENT = "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000023/nvda.htm"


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

    # The stand-in knows nothing about JPM: asking for it would fail the run.
    await script.bring_up_to_date(settings, ["NVDA"], transport=sec)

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


@pytest.mark.parametrize("missing", [SUBMISSIONS, DOCUMENT, FACTS])
async def test_one_answer_that_is_missing_stops_the_refresh(
    settings: Settings, sec: httpx.MockTransport, answers: dict[str, bytes], missing: str
) -> None:
    await script.keep_companies(settings, ["NVDA"])
    del answers[missing]

    with pytest.raises((script.Stopped, MarketLensError)):
        await script.bring_up_to_date(settings, ["NVDA"], transport=sec)


async def test_a_company_that_could_not_be_read_is_named(
    settings: Settings, sec: httpx.MockTransport, answers: dict[str, bytes]
) -> None:
    await script.keep_companies(settings, ["NVDA"])
    answers[SUBMISSIONS] = submissions(filingDate="not a day")

    with pytest.raises(script.Stopped, match="the list of filings could not be read: NVDA"):
        await script.bring_up_to_date(settings, ["NVDA"], transport=sec)
