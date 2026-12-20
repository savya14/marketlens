"""A database for the read API's tests, built only from the fixtures (spec read-api.md 6).

Every number is a real one: the five companyfacts payloads go through the real resolver, four
filings through the real Item parser, and JPMorgan's filings come from its submissions fixture.

    AAPL, COST, DE, GOOGL, NVDA   facts, resolved metrics, and the filings behind the facts
    NVDA, DE, COST                one of those filings parsed (with `pointer` Items)
    RTX                           one parsed 10-K, its MD&A by reference; no facts at all
    JPM                           10-K, 10-Q and 8-K filings from 2019, none parsed
    VZ                            one parsed 10-K, but outside the universe: served nowhere
"""

from datetime import UTC, date, datetime, time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, Filing
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.filings import insert_new_filings, parse_candidates
from marketlens.ingestion.metrics import (
    IdentifiedFact,
    build_calendar,
    load_concept_map,
    load_splits,
    resolve_company,
)
from marketlens.ingestion.sections import parse_document, store_result
from marketlens.ingestion.xbrl import (
    flatten_company_facts,
    load_filing_rows,
    load_identified_facts,
    replace_metrics,
    store_facts,
)
from tests.helpers import ROOT, FilingDocuments, SecFixtures, filing_rows, load_facts_fixture

FACTS_FROM = date(2017, 1, 1)
SECTORS = {
    "AAPL": "Information Technology",
    "COST": "Consumer Staples",
    "DE": "Industrials",
    "GOOGL": "Communication Services",
    "NVDA": "Information Technology",
}
UNIVERSE = ["AAPL", "COST", "DE", "GOOGL", "JPM", "NVDA", "RTX"]
OUTSIDER = "VZ"
PARSED = {
    "COST": "cost-10q-2024-12-19",
    "DE": "de-10k-2025-12-18",
    "NVDA": "nvda-10k-2025-02-26",
    "RTX": "rtx-10k-2019-02-07",
    "VZ": "vz-10k-2019-02-15",
}
NVDA_10K = "0001045810-25-000023"
RTX_10K = "0000101829-19-000007"
VZ_10K = "0000732712-19-000012"


def filed_at(day: date) -> datetime:
    return datetime.combine(day, time(), tzinfo=UTC)


async def seed_read_api(url: str, documents: FilingDocuments, sec: SecFixtures) -> None:
    """Fill an empty, migrated database."""
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            for ticker, sector in SECTORS.items():
                await _company_with_facts(session, ticker, sector)
            await _company_with_submissions(session, sec)
            for ticker, doc_id in PARSED.items():
                await _parsed_filing(session, ticker, doc_id, documents)
            await session.commit()
    finally:
        await engine.dispose()


async def _company_with_facts(session: AsyncSession, ticker: str, sector: str) -> None:
    payload = load_facts_fixture(ticker)
    company = Company(
        cik=f"{payload['cik']:010d}",
        ticker=ticker,
        name=payload["entityName"],
        sector=sector,
        in_universe=True,
    )
    session.add(company)
    await session.flush()
    facts = flatten_company_facts(payload, ended_on_or_after=FACTS_FROM).facts
    await store_facts(session, company.id, facts)
    for row in filing_rows([IdentifiedFact(i, fact) for i, fact in enumerate(facts, start=1)]):
        folder = row.accession_no.replace("-", "")
        session.add(
            Filing(
                company_id=company.id,
                accession_no=row.accession_no,
                form_type=row.form_type,
                filing_date=row.filing_date,
                filed_at=filed_at(row.filing_date),
                period_of_report=row.period_of_report,
                fiscal_year=row.fiscal_year,
                fiscal_period=row.fiscal_period,
                primary_doc_url=f"https://www.sec.gov/Archives/edgar/data/{payload['cik']}/{folder}/",
            )
        )
    await session.flush()
    stored = await load_identified_facts(session, company.id)
    resolved = resolve_company(
        ticker,
        stored,
        build_calendar(await load_filing_rows(session, company.id), stored),
        load_concept_map(ROOT / "config" / "concept_map.yaml"),
        load_splits(ROOT / "config" / "splits.yaml"),
    )
    await replace_metrics(session, company.id, resolved.rows)


async def _company_with_submissions(session: AsyncSession, sec: SecFixtures) -> None:
    submissions = sec.json(sec.submissions)
    company = Company(
        cik=sec.cik10,
        ticker=submissions["tickers"][0],
        name=submissions["name"],
        sic=submissions["sic"],
        fiscal_year_end=submissions["fiscalYearEnd"],
        exchange=submissions["exchanges"][0],
        in_universe=True,
    )
    session.add(company)
    await session.flush()
    block = parse_candidates(submissions["filings"]["recent"], sec.cik10, date(2019, 1, 1))
    await insert_new_filings(session, company.id, block.candidates)


async def _parsed_filing(
    session: AsyncSession, ticker: str, doc_id: str, documents: FilingDocuments
) -> None:
    entry = documents.entries[doc_id]
    by_accession = select(Filing).where(Filing.accession_no == entry["accession_no"])
    filing = await session.scalar(by_accession)
    if filing is None:
        company = Company(cik=entry["cik"], ticker=ticker, in_universe=ticker in UNIVERSE)
        session.add(company)
        await session.flush()
        filing = Filing(
            company_id=company.id,
            accession_no=entry["accession_no"],
            form_type=entry["form"],
            filing_date=date.fromisoformat(entry["filed"]),
            filed_at=filed_at(date.fromisoformat(entry["filed"])),
            period_of_report=date.fromisoformat(entry["period"]),
            primary_doc_url=entry["source_url"],
        )
        session.add(filing)
        await session.flush()
    parsed = parse_document(documents.read(doc_id), entry["form"])
    await store_result(session, filing.id, parsed.result, parsed.paragraphs)
