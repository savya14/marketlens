"""Storing the Item parser's output (spec read-api.md 3), on real Postgres and real filings."""

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, Filing, FilingSection
from marketlens.ingestion.parsers.items import PARSER_VERSION, parse_items
from marketlens.ingestion.parsers.models import ItemResult, ParseResult, Section
from marketlens.ingestion.sections import (
    item_statuses,
    paragraph_starts,
    parse_document,
    parse_file,
    section_kind_for,
    store_failure,
    store_result,
)
from tests.helpers import FilingDocuments

# Small fixtures that between them have every status but `combined` (see test_sections.py).
DOCUMENTS = (
    "rtx-10k-2019-02-07",  # 7, 7A and 8 by reference: partial
    "nvda-10k-2025-02-26",  # 8 is a pointer
    "pltr-10k-2021-02-26",  # all five found
    "ge-10q-2024-04-23",  # II.1A not found
    "cost-10q-2024-12-19",  # both found
)


@pytest_asyncio.fixture
async def company_id(db_session: AsyncSession) -> AsyncIterator[int]:
    company = Company(cik="0000000001", ticker="TEST", in_universe=True)
    db_session.add(company)
    await db_session.flush()
    yield company.id


async def add_filing(session: AsyncSession, company_id: int, accession: str, form: str) -> Filing:
    filing = Filing(
        company_id=company_id,
        accession_no=accession,
        form_type=form,
        filing_date=date(2024, 11, 1),
        filed_at=datetime(2024, 11, 1, tzinfo=UTC),
        primary_doc_url="https://www.sec.gov/Archives/x.htm",
        raw_path="0000000001/x/x.htm",
        status="downloaded",
    )
    session.add(filing)
    await session.flush()
    return filing


async def sections_of(session: AsyncSession, filing_id: int) -> list[FilingSection]:
    statement = (
        select(FilingSection)
        .where(FilingSection.filing_id == filing_id)
        .order_by(FilingSection.char_start)
        .execution_options(populate_existing=True)
    )
    return list((await session.scalars(statement)).all())


@pytest.mark.parametrize("doc_id", DOCUMENTS)
async def test_a_filing_is_stored_as_the_parser_returned_it_and_a_second_run_changes_nothing(
    db_session: AsyncSession, company_id: int, filing_documents: FilingDocuments, doc_id: str
) -> None:
    entry = filing_documents.entries[doc_id]
    result = parse_items(filing_documents.read(doc_id), entry["form"])
    filing = await add_filing(db_session, company_id, entry["accession_no"], entry["form"])

    written = await store_result(db_session, filing.id, result)
    stored = await sections_of(db_session, filing.id)
    await db_session.refresh(filing)

    assert written == len(stored) == len(result.sections) > 0
    text = filing_documents.text(doc_id)
    for row, section in zip(stored, result.sections, strict=True):
        assert row.text == text[row.char_start : row.char_end] == section.text
        assert row.item_code == section.item_code and row.title == section.title
        assert row.section_kind == section_kind_for(section.item_code)
        assert (row.parse_method, row.parse_confidence) == (
            section.parse_method,
            section.parse_confidence,
        )
    assert (filing.status, filing.parse_status) == ("parsed", result.status)
    assert filing.parser_version == PARSER_VERSION and filing.parsed_at is not None
    assert filing.item_statuses == item_statuses(result)
    found = {code for code, item in filing.item_statuses.items() if item["status"] == "found"}
    assert found == {row.item_code for row in stored}

    ids = [row.id for row in stored]
    assert await store_result(db_session, filing.id, result) == written
    assert [row.id for row in await sections_of(db_session, filing.id)] == ids


async def test_paragraph_starts_are_stored_and_never_outlive_their_text(
    db_session: AsyncSession, company_id: int, filing_documents: FilingDocuments
) -> None:
    parsed = parse_document(filing_documents.read("nvda-10k-2025-02-26"), "10-K")
    filing = await add_filing(db_session, company_id, "0001045810-25-000023", "10-K")

    await store_result(db_session, filing.id, parsed.result, parsed.paragraphs)
    rows = {row.item_code: row for row in await sections_of(db_session, filing.id)}

    assert set(parsed.paragraphs) == set(rows) == {"1", "1A", "7", "7A"}
    for code, row in rows.items():
        starts = row.paragraph_starts
        assert starts == parsed.paragraphs[code] and starts is not None
        assert starts[0] == 0 and starts == sorted(set(starts)) and starts[-1] < row.char_count
        assert all(row.text[start - 1] == " " for start in starts[1:])  # never inside a word
    mdna = rows["7"]
    assert mdna.paragraph_starts is not None
    ends = [*mdna.paragraph_starts[1:], mdna.char_count]
    lines = [mdna.text[a:b].strip() for a, b in zip(mdna.paragraph_starts, ends, strict=True)]
    assert "Revenue $ 130,497 $ 60,922 Up 114%" in lines  # a table row is one line
    assert "Operating expenses $ 16,405 $ 11,329 Up 45%" in lines

    await store_result(db_session, filing.id, parsed.result)  # positions not given: unknown
    assert [r.paragraph_starts for r in await sections_of(db_session, filing.id)] == [None] * 4


def lines_of(*blocks: str, char_start: int = 100) -> list[str]:
    """The lines that a section made of these blocks is cut into."""
    text = " ".join(blocks)
    offsets = [char_start + len(" ".join(blocks[:i])) + (1 if i else 0) for i in range(len(blocks))]
    section = Section("7", "t", text, char_start, char_start + len(text), len(text), "heading", 0.9)
    # Blocks of the sections before and after it must not matter.
    starts = paragraph_starts(section, [0, 50, *offsets, char_start + len(text) + 1])
    ends = [*starts[1:], len(text)]
    return [text[a:b].strip() for a, b in zip(starts, ends, strict=True)]


PROSE = (
    "We compete with many companies, and this sentence is longer than any label in a table can be,"
    " so it is prose."
)


@pytest.mark.parametrize(
    ("blocks", "lines"),
    [
        pytest.param([PROSE, PROSE], [PROSE, PROSE], id="paragraphs"),
        pytest.param(
            ["Revenue", "$", "10", "%", "Cost of revenue", "—", "(3)"],
            ["Revenue $ 10 %", "Cost of revenue — (3)"],
            id="table rows",
        ),
        pytest.param(["Year Ended", "Jan 25, 2026"], ["Year Ended Jan 25, 2026"], id="a date"),
        pytest.param([PROSE, "12", "Next"], [PROSE, "12", "Next"], id="a page number after prose"),
        pytest.param(["•", PROSE, "•", "Two"], [f"• {PROSE}", "• Two"], id="bullets on their own"),
        pytest.param(["One"], ["One"], id="one block"),
    ],
)
def test_where_lines_start(blocks: list[str], lines: list[str]) -> None:
    assert lines_of(*blocks) == lines


def test_a_section_that_starts_inside_a_block_still_starts_a_line() -> None:
    section = Section("7", "t", "two three", 4, 13, 9, "heading", 0.9)

    assert paragraph_starts(section, [0, 8]) == [0, 4]
    assert paragraph_starts(section, []) == [0]


async def test_a_reparse_replaces_changed_text_and_removes_an_item_that_is_gone(
    db_session: AsyncSession, company_id: int, filing_documents: FilingDocuments
) -> None:
    result = parse_items(filing_documents.read("cost-10q-2024-12-19"), "10-Q")
    filing = await add_filing(db_session, company_id, "0000909832-24-000079", "10-Q")
    await store_result(db_session, filing.id, result)
    before = {row.item_code: row.id for row in await sections_of(db_session, filing.id)}
    mdna = result.items[0].section
    assert mdna is not None and set(before) == {"I.2", "II.1A"}

    # A later parser version ends the MD&A ten characters earlier and no longer finds II.1A.
    shorter = replace(
        mdna, text=mdna.text[:-10], char_end=mdna.char_end - 10, char_count=mdna.char_count - 10
    )
    later = ParseResult(
        "10-Q", (ItemResult("I.2", "found", shorter), ItemResult("II.1A", "not_found")), (), "2"
    )
    await store_result(db_session, filing.id, later)

    (row,) = await sections_of(db_session, filing.id)
    await db_session.refresh(filing)
    assert (row.item_code, row.text, row.id) == ("I.2", shorter.text, before["I.2"])
    assert filing.parser_version == "2"
    assert filing.item_statuses == {"I.2": {"status": "found"}, "II.1A": {"status": "not_found"}}


async def test_one_filings_parse_leaves_another_filings_sections_alone(
    db_session: AsyncSession, company_id: int, filing_documents: FilingDocuments
) -> None:
    result = parse_items(filing_documents.read("cost-10q-2024-12-19"), "10-Q")
    first = await add_filing(db_session, company_id, "0000909832-24-000079", "10-Q")
    second = await add_filing(db_session, company_id, "0000909832-24-000080", "10-Q")
    await store_result(db_session, first.id, result)

    await store_result(db_session, second.id, parse_items(b"<p>Nothing.</p>", "10-Q"))

    await db_session.refresh(second)
    assert len(await sections_of(db_session, first.id)) == 2
    assert await sections_of(db_session, second.id) == []
    assert (second.status, second.parse_status) == ("parsed", "unsupported")


async def test_a_nul_character_is_stored_as_a_space_and_offsets_stay(
    db_session: AsyncSession, company_id: int, filing_documents: FilingDocuments
) -> None:
    result = parse_items(filing_documents.read("cost-10q-2024-12-19"), "10-Q")
    risk = result.items[1].section
    assert risk is not None
    odd = replace(risk, text="\x00" + risk.text[1:], title="Risk\x00Factors")
    filing = await add_filing(db_session, company_id, "0000909832-24-000079", "10-Q")

    items = (result.items[0], ItemResult("II.1A", "found", odd))
    await store_result(db_session, filing.id, replace(result, items=items))

    row = (await sections_of(db_session, filing.id))[-1]
    assert row.text == " " + risk.text[1:] and row.char_count == risk.char_count
    assert row.title == "Risk Factors"


async def test_a_missing_file_fails_the_filing_with_the_message_and_keeps_its_sections(
    db_session: AsyncSession,
    company_id: int,
    filing_documents: FilingDocuments,
    tmp_path: Path,
) -> None:
    filing = await add_filing(db_session, company_id, "0000909832-24-000079", "10-Q")
    result = parse_items(filing_documents.read("cost-10q-2024-12-19"), "10-Q")
    await store_result(db_session, filing.id, result)

    with pytest.raises(FileNotFoundError) as raised:
        parse_file(tmp_path / "gone.htm", "10-Q")
    await store_failure(db_session, filing.id, raised.value)

    await db_session.refresh(filing)
    assert filing.status == "failed"
    assert filing.error is not None and filing.error.startswith("FileNotFoundError: ")
    assert "gone.htm" in filing.error
    assert len(await sections_of(db_session, filing.id)) == 2

    await store_result(db_session, filing.id, result)  # the next good parse clears the message
    await db_session.refresh(filing)
    assert filing.status == "parsed"
    assert await db_session.scalar(select(Filing.error).where(Filing.id == filing.id)) is None


async def test_a_long_error_message_is_cut(db_session: AsyncSession, company_id: int) -> None:
    filing = await add_filing(db_session, company_id, "0000909832-24-000079", "10-Q")

    await store_failure(db_session, filing.id, ValueError("x" * 5000))

    await db_session.refresh(filing)
    assert filing.error is not None and len(filing.error) == 1000
