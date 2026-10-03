"""The `filings` table against the migrated schema.

CHECK constraints are covered here, not by the Alembic drift test, which does not compare them.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, Filing

ACCESSION = "0000320193-24-000123"
DOC_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"


async def add_company(session: AsyncSession, cik: str = "0000320193", ticker: str = "AAPL") -> int:
    company = Company(cik=cik, ticker=ticker)
    session.add(company)
    await session.flush()
    return company.id


def make_filing(company_id: int, **overrides: Any) -> Filing:
    values: dict[str, Any] = {
        "company_id": company_id,
        "accession_no": ACCESSION,
        "form_type": "10-K",
        "filing_date": date(2024, 11, 1),
        "filed_at": datetime(2024, 11, 1, 20, 30, tzinfo=UTC),
        "primary_doc_url": DOC_URL,
    }
    values.update(overrides)
    return Filing(**values)


# --------------------------------------------------------------------------------------
# Columns and defaults
# --------------------------------------------------------------------------------------


async def test_insert_and_read_back_with_defaults(db_session: AsyncSession) -> None:
    filing = make_filing(await add_company(db_session))
    db_session.add(filing)
    await db_session.flush()
    await db_session.refresh(filing)

    assert isinstance(filing.id, int)
    assert filing.status == "discovered"
    assert filing.period_of_report is None
    assert filing.fiscal_year is None
    assert filing.fiscal_period is None
    assert filing.raw_path is None
    assert filing.parser_version is None
    assert filing.parsed_at is None
    assert filing.error is None


async def test_status_defaults_to_discovered_in_the_database(db_session: AsyncSession) -> None:
    # Bypass the ORM so only the server-side default can supply the value.
    company_id = await add_company(db_session)

    result = await db_session.execute(
        text(
            "insert into filings (company_id, accession_no, form_type, filing_date, filed_at, "
            "primary_doc_url) values (:company_id, :accession_no, '10-K', '2024-11-01', "
            "'2024-11-01T20:30:00Z', :url) returning status"
        ),
        {"company_id": company_id, "accession_no": ACCESSION, "url": DOC_URL},
    )

    assert result.scalar_one() == "discovered"


async def test_all_columns_round_trip(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    db_session.add(
        make_filing(
            company_id,
            form_type="10-Q",
            # Accepted just after midnight UTC, but filed on the 6th: the two must stay separate.
            filing_date=date(2026, 8, 6),
            filed_at=datetime(2026, 8, 7, 0, 19, 3, tzinfo=UTC),
            period_of_report=date(2026, 6, 30),
            fiscal_year=2026,
            fiscal_period="Q2",
            raw_path="0000320193/0000320193-24-000123/aapl-20240928.htm",
            status="parsed",
            parser_version="1",
            parsed_at=datetime(2026, 8, 7, 3, 0, tzinfo=UTC),
        )
    )
    db_session.add(
        make_filing(
            company_id,
            accession_no="0000320193-24-000124",
            status="failed",
            error="EdgarNotFound: 404 for https://www.sec.gov/x",
        )
    )
    await db_session.flush()

    filing = (
        await db_session.execute(
            text("select * from filings where accession_no = :accession"), {"accession": ACCESSION}
        )
    ).one()
    failed = (
        await db_session.execute(
            text("select status, error, raw_path from filings where status = 'failed'")
        )
    ).one()
    assert tuple(failed) == ("failed", "EdgarNotFound: 404 for https://www.sec.gov/x", None)

    assert filing.form_type == "10-Q"
    assert filing.filing_date == date(2026, 8, 6)
    assert filing.filed_at == datetime(2026, 8, 7, 0, 19, 3, tzinfo=UTC)
    assert filing.filed_at.utcoffset() is not None
    assert filing.period_of_report == date(2026, 6, 30)
    assert (filing.fiscal_year, filing.fiscal_period) == (2026, "Q2")
    assert filing.raw_path == "0000320193/0000320193-24-000123/aapl-20240928.htm"
    assert (filing.status, filing.parser_version) == ("parsed", "1")
    assert filing.parsed_at == datetime(2026, 8, 7, 3, 0, tzinfo=UTC)


async def test_a_company_can_have_many_filings(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    db_session.add(make_filing(company_id, accession_no="0000320193-24-000123"))
    db_session.add(make_filing(company_id, accession_no="0000320193-24-000124", form_type="8-K"))

    await db_session.flush()


@pytest.mark.parametrize("column", ["form_type", "filing_date", "filed_at", "primary_doc_url"])
async def test_required_columns_cannot_be_null(db_session: AsyncSession, column: str) -> None:
    db_session.add(make_filing(await add_company(db_session), **{column: None}))

    with pytest.raises(IntegrityError, match="null value in column"):
        await db_session.flush()


# --------------------------------------------------------------------------------------
# Keys
# --------------------------------------------------------------------------------------


async def test_duplicate_accession_number_is_rejected(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    other_company_id = await add_company(db_session, cik="0000789019", ticker="MSFT")
    db_session.add(make_filing(company_id))
    await db_session.flush()

    db_session.add(make_filing(other_company_id))  # same accession number, another company
    with pytest.raises(IntegrityError, match="uq_filings_accession_no"):
        await db_session.flush()


async def test_company_must_exist(db_session: AsyncSession) -> None:
    db_session.add(make_filing(company_id=999_999))

    with pytest.raises(IntegrityError, match="fk_filings_company_id_companies"):
        await db_session.flush()


async def test_a_company_with_filings_cannot_be_deleted(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    db_session.add(make_filing(company_id))
    await db_session.flush()

    with pytest.raises(IntegrityError, match="fk_filings_company_id_companies"):
        await db_session.execute(text("delete from companies where id = :id"), {"id": company_id})


# --------------------------------------------------------------------------------------
# CHECK constraints
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_accession",
    [
        "000032019324000123",  # no dashes
        "0000320193-24-00012",  # sequence too short
        "000032019-24-0001234",  # filer id too short
        "0000320193_24_000123",  # wrong separator
        "ABCDEFGHIJ-24-000123",  # not digits
        "0000320193-24-00012x",  # junk in the sequence
        "",
    ],
)
async def test_accession_number_must_have_the_sec_format(
    db_session: AsyncSession, bad_accession: str
) -> None:
    db_session.add(make_filing(await add_company(db_session), accession_no=bad_accession))

    with pytest.raises(IntegrityError, match="ck_filings_accession_no_format"):
        await db_session.flush()


@pytest.mark.parametrize("status", ["discovered", "downloaded", "parsed", "indexed", "failed"])
async def test_every_documented_status_is_accepted(db_session: AsyncSession, status: str) -> None:
    db_session.add(make_filing(await add_company(db_session), status=status))

    await db_session.flush()


@pytest.mark.parametrize("status", ["done", "Discovered", ""])
async def test_unknown_status_is_rejected(db_session: AsyncSession, status: str) -> None:
    db_session.add(make_filing(await add_company(db_session), status=status))

    with pytest.raises(IntegrityError, match="ck_filings_status_known"):
        await db_session.flush()


@pytest.mark.parametrize(
    "fiscal",
    [{"fiscal_year": None, "fiscal_period": None}, {"fiscal_year": 2024, "fiscal_period": "FY"}],
    ids=["neither", "both"],
)
async def test_fiscal_year_and_period_may_be_both_null_or_both_set(
    db_session: AsyncSession, fiscal: dict[str, Any]
) -> None:
    db_session.add(make_filing(await add_company(db_session), **fiscal))

    await db_session.flush()


@pytest.mark.parametrize(
    "fiscal",
    [{"fiscal_year": 2024, "fiscal_period": None}, {"fiscal_year": None, "fiscal_period": "Q1"}],
    ids=["year-only", "period-only"],
)
async def test_fiscal_year_without_period_or_the_reverse_is_rejected(
    db_session: AsyncSession, fiscal: dict[str, Any]
) -> None:
    db_session.add(make_filing(await add_company(db_session), **fiscal))

    with pytest.raises(IntegrityError, match="ck_filings_fiscal_year_and_period_together"):
        await db_session.flush()


async def test_a_failed_filing_may_carry_an_error_or_none(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    db_session.add(make_filing(company_id, status="failed", error="EdgarBlocked: stopped"))
    db_session.add(make_filing(company_id, accession_no="0000320193-24-000124", status="failed"))

    await db_session.flush()


@pytest.mark.parametrize("status", ["discovered", "downloaded", "parsed", "indexed"])
async def test_an_error_on_a_filing_that_has_not_failed_is_rejected(
    db_session: AsyncSession, status: str
) -> None:
    db_session.add(make_filing(await add_company(db_session), status=status, error="stale"))

    with pytest.raises(IntegrityError, match="ck_filings_error_only_when_failed"):
        await db_session.flush()


async def test_moving_a_failed_filing_on_requires_clearing_its_error(
    db_session: AsyncSession,
) -> None:
    company_id = await add_company(db_session)
    db_session.add(make_filing(company_id, status="failed", error="EdgarNotFound: 404"))
    await db_session.flush()

    with pytest.raises(IntegrityError, match="ck_filings_error_only_when_failed"):
        await db_session.execute(text("update filings set status = 'downloaded'"))


# --------------------------------------------------------------------------------------
# Schema shape
# --------------------------------------------------------------------------------------


async def test_the_company_form_year_index_exists(db_session: AsyncSession) -> None:
    result = await db_session.execute(
        text("select indexdef from pg_indexes where indexname = :name"),
        {"name": "ix_filings_company_id_form_type_fiscal_year"},
    )

    (indexdef,) = result.scalars()
    assert indexdef.endswith("(company_id, form_type, fiscal_year)")


async def test_constraint_names_follow_the_naming_convention(db_session: AsyncSession) -> None:
    result = await db_session.execute(
        text("select conname from pg_constraint where conrelid = 'filings'::regclass")
    )

    assert {
        "pk_filings",
        "uq_filings_accession_no",
        "fk_filings_company_id_companies",
        "ck_filings_accession_no_format",
        "ck_filings_status_known",
        "ck_filings_fiscal_year_and_period_together",
        "ck_filings_error_only_when_failed",
    } <= set(result.scalars())
