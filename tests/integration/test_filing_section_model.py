"""`filing_sections` and the parse columns of `filings` against the migrated schema.

CHECK constraints are covered here, not by the Alembic drift test, which does not compare them.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, Filing, FilingSection

BODY = "Item 1A. Risk Factors. The risks we face."


async def add_filing(session: AsyncSession, **overrides: Any) -> Filing:
    company = Company(cik="0000320193", ticker="AAPL")
    session.add(company)
    await session.flush()
    values: dict[str, Any] = {
        "company_id": company.id,
        "accession_no": "0000320193-24-000123",
        "form_type": "10-K",
        "filing_date": date(2024, 11, 1),
        "filed_at": datetime(2024, 11, 1, 20, 30, tzinfo=UTC),
        "primary_doc_url": "https://www.sec.gov/Archives/edgar/data/320193/aapl-20240928.htm",
    }
    filing = Filing(**{**values, **overrides})
    session.add(filing)
    await session.flush()
    return filing


def make_section(filing_id: int, **overrides: Any) -> FilingSection:
    values: dict[str, Any] = {
        "filing_id": filing_id,
        "item_code": "1A",
        "section_kind": "risk_factors",
        "title": "Risk Factors",
        "text": BODY,
        "char_start": 1_000,
        "char_end": 1_000 + len(BODY),
        "char_count": len(BODY),
        "parse_method": "heading",
        "parse_confidence": 0.9,
    }
    return FilingSection(**{**values, **overrides})


async def test_a_section_is_stored_and_read_back(db_session: AsyncSession) -> None:
    section = make_section((await add_filing(db_session)).id)
    db_session.add(section)
    await db_session.flush()
    await db_session.refresh(section)

    assert isinstance(section.id, int) and section.text == BODY
    assert (section.char_start, section.char_count) == (1_000, len(BODY))
    assert (section.parse_method, section.parse_confidence) == ("heading", 0.9)


async def test_text_is_counted_in_characters_not_bytes(db_session: AsyncSession) -> None:
    # Offsets are Python string indexes; the CHECK uses length(), which counts characters too.
    body = "naïve “quotes” \U0001f4c8"
    section = make_section(
        (await add_filing(db_session)).id,
        text=body,
        char_start=0,
        char_end=len(body),
        char_count=len(body),
    )
    db_session.add(section)

    await db_session.flush()


async def test_a_filing_has_one_section_per_item(db_session: AsyncSession) -> None:
    filing = await add_filing(db_session)
    db_session.add_all([make_section(filing.id), make_section(filing.id)])

    with pytest.raises(IntegrityError, match="uq_filing_sections_filing_id"):
        await db_session.flush()


async def test_deleting_a_filing_deletes_its_sections(db_session: AsyncSession) -> None:
    filing = await add_filing(db_session)
    db_session.add(make_section(filing.id))
    await db_session.flush()

    await db_session.execute(delete(Filing).where(Filing.id == filing.id))

    assert await db_session.scalar(select(func.count()).select_from(FilingSection)) == 0


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"item_code": "2"}, "item_code_known"),
        ({"item_code": "1a"}, "item_code_known"),
        ({"section_kind": "risks"}, "section_kind_known"),
        ({"parse_method": "guess"}, "parse_method_known"),
        ({"parse_confidence": 0.49}, "parse_confidence_in_range"),
        ({"parse_confidence": 1.01}, "parse_confidence_in_range"),
        ({"char_start": -1, "char_end": len(BODY) - 1}, "offsets_in_order"),
        ({"text": "", "char_end": 1_000, "char_count": 0}, "offsets_in_order"),
        ({"char_count": len(BODY) - 1}, "char_count_matches"),
        ({"char_end": 1_001 + len(BODY), "char_count": 1 + len(BODY)}, "char_count_matches_text"),
        ({"paragraph_starts": [3, 9]}, "paragraph_starts_from_zero"),
    ],
)
async def test_the_checks_refuse_a_malformed_section(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    db_session.add(make_section((await add_filing(db_session)).id, **overrides))

    with pytest.raises(IntegrityError, match=f"ck_filing_sections_{constraint}"):
        await db_session.flush()


# --------------------------------------------------------------------------------------
# filings.parse_status and item_statuses
# --------------------------------------------------------------------------------------

STATUSES = {"7": {"status": "found"}, "7A": {"status": "combined", "combined_into": "7"}}


async def test_a_new_filing_has_no_parse_outcome(db_session: AsyncSession) -> None:
    filing = await add_filing(db_session)
    await db_session.refresh(filing)

    assert filing.parse_status is None and filing.item_statuses is None
    # SQL NULL, not the JSON value null, or `is null` in queries and in the CHECK would miss it.
    assert await db_session.scalar(text("select count(*) from filings where item_statuses is null"))


async def test_item_statuses_can_be_queried_in_sql(db_session: AsyncSession) -> None:
    await add_filing(db_session, parse_status="partial", item_statuses=STATUSES)

    found = await db_session.execute(
        text("select item_statuses #>> '{7,status}', item_statuses #>> '{7A,combined_into}'"
             " from filings")
    )  # fmt: skip

    assert found.one() == ("found", "7")


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"parse_status": "good", "item_statuses": STATUSES}, "parse_status_known"),
        ({"parse_status": "ok"}, "parse_status_and_item_statuses_together"),
        ({"item_statuses": STATUSES}, "parse_status_and_item_statuses_together"),
    ],
)
async def test_the_parse_columns_are_checked(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError, match=f"ck_filings_{constraint}"):
        await add_filing(db_session, **overrides)
