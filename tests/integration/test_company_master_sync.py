"""The company master sync against a real Postgres (and, further down, a real Redis).

Every test runs inside the `db_session` savepoint, so nothing is left in the shared database.
"""

import dataclasses

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.core.config import Settings
from marketlens.db.models import Company
from marketlens.ingestion.company_master import (
    ResolvedCompany,
    SyncResult,
    load_universe,
    resolve_universe,
    upsert_companies,
)
from tests.conftest import ROOT, SecFixtures

UNIVERSE_FILE = ROOT / Settings.model_fields["universe_file"].default


def real_universe(sec_fixtures: SecFixtures) -> list[ResolvedCompany]:
    """All 50 universe companies, resolved from the real (trimmed) SEC ticker map."""
    ticker_map = sec_fixtures.json(sec_fixtures.ticker_map)
    return resolve_universe(load_universe(UNIVERSE_FILE), ticker_map)


def company(
    cik: int, ticker: str, name: str = "ACME INC", sector: str = "Energy"
) -> ResolvedCompany:
    return ResolvedCompany(cik=f"{cik:010d}", ticker=ticker, name=name, sector=sector)


async def all_rows(session: AsyncSession) -> dict[str, Company]:
    return {row.cik: row for row in (await session.scalars(select(Company))).all()}


async def row_versions(session: AsyncSession) -> dict[str, str]:
    """Each row's physical location. Any UPDATE writes a new row version, which moves the ctid,
    so an unchanged ctid proves the row was not written (xmin cannot show that inside one
    transaction)."""
    result = await session.execute(text("select cik, ctid::text from companies"))
    return {cik: ctid for cik, ctid in result}


async def count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(Company)) or 0)


# --------------------------------------------------------------------------------------
# First sync
# --------------------------------------------------------------------------------------


async def test_first_sync_inserts_every_universe_company(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    resolved = real_universe(sec_fixtures)

    result = await upsert_companies(db_session, resolved)

    assert result == SyncResult(inserted=50, updated=0, unchanged=0, deactivated=0)
    rows = await all_rows(db_session)
    assert len(rows) == 50
    for expected in resolved:
        row = rows[expected.cik]
        assert (row.ticker, row.name, row.sector) == (
            expected.ticker,
            expected.name,
            expected.sector,
        )
        assert row.in_universe is True
        assert isinstance(row.id, int)


async def test_jpmorgan_is_stored_under_its_padded_cik_string(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    await upsert_companies(db_session, real_universe(sec_fixtures))

    jpm = (await db_session.scalars(select(Company).where(Company.ticker == "JPM"))).one()

    assert jpm.cik == sec_fixtures.cik10 == "0000019617"
    assert jpm.name == "JPMORGAN CHASE & CO"
    assert jpm.sector == "Financials"


async def test_columns_the_sync_does_not_own_stay_empty(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    await upsert_companies(db_session, real_universe(sec_fixtures))

    for row in (await all_rows(db_session)).values():
        assert (row.industry, row.sic, row.exchange, row.fiscal_year_end) == (None,) * 4


# --------------------------------------------------------------------------------------
# Running it again: no duplicates, no writes
# --------------------------------------------------------------------------------------


async def test_a_second_sync_creates_no_duplicates_and_writes_nothing(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    resolved = real_universe(sec_fixtures)
    await upsert_companies(db_session, resolved)
    before = await row_versions(db_session)

    result = await upsert_companies(db_session, resolved)

    assert result == SyncResult(inserted=0, updated=0, unchanged=50, deactivated=0)
    assert await count(db_session) == 50
    assert await row_versions(db_session) == before  # not one row was rewritten


async def test_many_repeated_syncs_still_leave_one_row_per_company(
    db_session: AsyncSession, sec_fixtures: SecFixtures
) -> None:
    resolved = real_universe(sec_fixtures)

    for _ in range(4):
        await upsert_companies(db_session, resolved)

    assert await count(db_session) == 50
    ciks = (await db_session.scalars(select(Company.cik))).all()
    assert len(set(ciks)) == len(ciks)


# --------------------------------------------------------------------------------------
# Changes between runs
# --------------------------------------------------------------------------------------


async def test_a_changed_name_or_sector_is_updated_in_place(db_session: AsyncSession) -> None:
    await upsert_companies(db_session, [company(1, "AAA"), company(2, "BBB")])
    first = await all_rows(db_session)
    ids = {cik: row.id for cik, row in first.items()}

    result = await upsert_companies(
        db_session,
        [company(1, "AAA", name="ACME HOLDINGS", sector="Utilities"), company(2, "BBB")],
    )

    assert result == SyncResult(inserted=0, updated=1, unchanged=1, deactivated=0)
    rows = await all_rows(db_session)
    assert (rows["0000000001"].name, rows["0000000001"].sector) == ("ACME HOLDINGS", "Utilities")
    assert {cik: row.id for cik, row in rows.items()} == ids  # the same rows, not new ones


async def test_a_ticker_change_for_the_same_cik_updates_the_row_not_adds_one(
    db_session: AsyncSession,
) -> None:
    # Like FB becoming META: the CIK is the identity, the ticker is just a label.
    db_session.add(Company(cik="0001326801", ticker="FB", name="Facebook, Inc.", in_universe=True))
    await db_session.flush()

    result = await upsert_companies(
        db_session, [company(1326801, "META", name="Meta Platforms, Inc.")]
    )

    assert result == SyncResult(inserted=0, updated=1, unchanged=0, deactivated=0)
    rows = await all_rows(db_session)
    assert len(rows) == 1
    assert (rows["0001326801"].ticker, rows["0001326801"].name) == ("META", "Meta Platforms, Inc.")


async def test_columns_filled_in_by_later_enrichment_survive_a_sync(
    db_session: AsyncSession,
) -> None:
    db_session.add(
        Company(
            cik="0000019617",
            ticker="JPM",
            name="old name",
            industry="Banks",
            sic="6021",
            exchange="NYSE",
            fiscal_year_end="1231",
            in_universe=False,
        )
    )
    await db_session.flush()

    result = await upsert_companies(
        db_session, [company(19617, "JPM", name="JPMORGAN CHASE & CO", sector="Financials")]
    )

    assert result.updated == 1
    row = (await all_rows(db_session))["0000019617"]
    assert (row.name, row.sector, row.in_universe) == ("JPMORGAN CHASE & CO", "Financials", True)
    assert (row.industry, row.sic, row.exchange, row.fiscal_year_end) == (
        "Banks",
        "6021",
        "NYSE",
        "1231",
    )


async def test_a_company_outside_the_universe_is_added_to_it(db_session: AsyncSession) -> None:
    db_session.add(Company(cik="0000000005", ticker="EEE", in_universe=False))
    await db_session.flush()

    result = await upsert_companies(db_session, [company(5, "EEE", name="EEE CORP")])

    assert result == SyncResult(inserted=0, updated=1, unchanged=0, deactivated=0)
    assert (await all_rows(db_session))["0000000005"].in_universe is True


# --------------------------------------------------------------------------------------
# Companies dropped from the universe file
# --------------------------------------------------------------------------------------


async def test_a_company_dropped_from_the_file_is_kept_but_deactivated(
    db_session: AsyncSession,
) -> None:
    await upsert_companies(db_session, [company(1, "AAA"), company(2, "BBB")])

    result = await upsert_companies(db_session, [company(1, "AAA")])

    assert result == SyncResult(inserted=0, updated=0, unchanged=1, deactivated=1)
    rows = await all_rows(db_session)
    assert len(rows) == 2  # never deleted
    assert rows["0000000001"].in_universe is True
    assert rows["0000000002"].in_universe is False
    assert rows["0000000002"].ticker == "BBB"  # and the rest of its data is intact


async def test_a_company_that_is_already_inactive_is_not_touched(
    db_session: AsyncSession,
) -> None:
    db_session.add(Company(cik="0000000009", ticker="OLD", name="LEFT LONG AGO", in_universe=False))
    await db_session.flush()
    await upsert_companies(db_session, [company(1, "AAA")])
    before = await row_versions(db_session)

    result = await upsert_companies(db_session, [company(1, "AAA")])

    assert result == SyncResult(inserted=0, updated=0, unchanged=1, deactivated=0)
    assert await row_versions(db_session) == before


async def test_a_company_added_back_to_the_file_is_reactivated(db_session: AsyncSession) -> None:
    await upsert_companies(db_session, [company(1, "AAA"), company(2, "BBB")])
    await upsert_companies(db_session, [company(1, "AAA")])

    result = await upsert_companies(db_session, [company(1, "AAA"), company(2, "BBB")])

    assert result == SyncResult(inserted=0, updated=1, unchanged=1, deactivated=0)
    assert (await all_rows(db_session))["0000000002"].in_universe is True
    assert await count(db_session) == 2


# --------------------------------------------------------------------------------------
# Refusals
# --------------------------------------------------------------------------------------


async def test_an_empty_universe_is_refused_rather_than_deactivating_everything(
    db_session: AsyncSession,
) -> None:
    await upsert_companies(db_session, [company(1, "AAA")])

    with pytest.raises(ValueError, match="empty universe"):
        await upsert_companies(db_session, [])

    assert (await all_rows(db_session))["0000000001"].in_universe is True


async def test_the_same_cik_twice_in_the_input_is_refused(db_session: AsyncSession) -> None:
    with pytest.raises(ValueError, match="twice"):
        await upsert_companies(db_session, [company(1, "AAA"), company(1, "AAA-B")])

    assert await count(db_session) == 0


async def test_a_ticker_that_belongs_to_another_company_fails_loudly(
    db_session: AsyncSession,
) -> None:
    db_session.add(Company(cik="0000000001", ticker="AAA", in_universe=False))
    await db_session.flush()

    with pytest.raises(IntegrityError, match="uq_companies_ticker"):
        await upsert_companies(db_session, [company(2, "AAA")])


async def test_the_input_is_not_modified(db_session: AsyncSession) -> None:
    resolved = [company(1, "AAA"), company(2, "BBB")]
    snapshot = [dataclasses.replace(c) for c in resolved]

    await upsert_companies(db_session, resolved)

    assert resolved == snapshot
