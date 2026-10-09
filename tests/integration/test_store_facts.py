"""Storing company facts (spec xbrl-facts.md 4.3) against the migrated schema."""

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, FinancialFact
from marketlens.ingestion import xbrl
from marketlens.ingestion.xbrl import Fact, StoreResult, flatten_company_facts, store_facts
from tests.helpers import SecFixtures


async def add_company(session: AsyncSession) -> int:
    company = Company(cik="0000019617", ticker="JPM")
    session.add(company)
    await session.flush()
    return company.id


def fixture_facts(sec_fixtures: SecFixtures) -> list[Fact]:
    return flatten_company_facts(
        json.loads(sec_fixtures.company_facts), ended_on_or_after=date(1990, 1, 1)
    ).facts


async def count(session: AsyncSession) -> int:
    return int(
        (await session.execute(select(func.count()).select_from(FinancialFact))).scalar_one()
    )


async def test_every_fact_of_the_fixture_is_stored_once(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    company_id = await add_company(db_session)
    facts = fixture_facts(sec_fixtures)

    result = await store_facts(db_session, company_id, facts)

    assert result == StoreResult(len(facts), 0, 0)
    assert await count(db_session) == len(facts)


async def test_storing_the_same_facts_again_changes_nothing(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    company_id = await add_company(db_session)
    facts = fixture_facts(sec_fixtures)
    await store_facts(db_session, company_id, facts)

    result = await store_facts(db_session, company_id, facts)

    assert result == StoreResult(0, 0, len(facts))
    assert await count(db_session) == len(facts)  # the instants were not duplicated
    rows = (await db_session.scalars(select(FinancialFact.updated_at))).all()
    assert all(updated is None for updated in rows)


async def test_a_changed_value_or_a_new_frame_updates_the_row(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    company_id = await add_company(db_session)
    facts = fixture_facts(sec_fixtures)
    await store_facts(db_session, company_id, facts)
    unframed = next(i for i, f in enumerate(facts) if f.frame is None)
    changed = next(i for i, f in enumerate(facts) if f.frame is not None and i != unframed)
    newer = list(facts)
    newer[unframed] = replace(facts[unframed], frame="CY2030Q1")
    newer[changed] = replace(facts[changed], value=facts[changed].value + 1)

    result = await store_facts(db_session, company_id, newer)

    assert result == StoreResult(0, 2, len(facts) - 2)
    row = (
        await db_session.scalars(
            select(FinancialFact).where(
                FinancialFact.concept == facts[unframed].concept,
                FinancialFact.period_end == facts[unframed].period_end,
                FinancialFact.accession_no == facts[unframed].accession_no,
                FinancialFact.unit == facts[unframed].unit,
                FinancialFact.period_start.is_not_distinct_from(facts[unframed].period_start),
            )
        )
    ).one()
    assert row.frame == "CY2030Q1" and row.updated_at is not None


async def test_a_second_company_may_hold_the_same_filing_numbers(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    first = await add_company(db_session)
    other = Company(cik="0000320193", ticker="AAPL")
    db_session.add(other)
    await db_session.flush()
    facts = fixture_facts(sec_fixtures)

    await store_facts(db_session, first, facts)
    result = await store_facts(db_session, other.id, facts)

    assert result.inserted == len(facts)


async def test_small_batches_store_the_same_rows(
    db_session: AsyncSession, sec_fixtures: SecFixtures, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(xbrl, "STORE_BATCH_ROWS", 7)
    company_id = await add_company(db_session)
    facts = fixture_facts(sec_fixtures)

    result = await store_facts(db_session, company_id, facts)

    assert result.inserted == len(facts) and await count(db_session) == len(facts)


async def test_nothing_to_store_is_nothing(db_session: AsyncSession) -> None:
    assert await store_facts(db_session, await add_company(db_session), []) == StoreResult(0, 0, 0)


async def test_decimals_come_back_exactly(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    fact = Fact(
        taxonomy="us-gaap",
        concept="EarningsPerShareDiluted",
        unit="USD/shares",
        value=Decimal("6.13"),
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        accession_no="0000019617-25-000123",
        form="10-K",
        filed_on=date(2025, 2, 14),
        filing_fy=2024,
        filing_fp="FY",
        frame=None,
    )

    await store_facts(db_session, company_id, [fact])

    stored = (await db_session.scalars(select(FinancialFact.value))).one()
    assert stored == Decimal("6.13")
