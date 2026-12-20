"""Parse sections: what the Item parser finds in a downloaded filing, stored in the database.

This is step 3 of the TRD's filing pipeline (section 4); the rules are in docs/specs/read-api.md,
section 3. `parse_items` is a pure function (bytes in, `ParseResult` out); this module feeds it the
downloaded document and keeps the result in `filing_sections` and on the filing.

    section_kind_for / item_statuses   a result -> the values to store             (pure)
    parse_file                         path -> ParseResult: CPU work, no database
    store_result / store_failure       one filing's outcome, in the caller's transaction

An upsert, not delete and insert: a section keeps its id when its filing is parsed again, so rows
that reference it (`chunks`, W5) stay valid until they are rebuilt.
"""

from pathlib import Path
from typing import Literal, get_args

from sqlalchemy import delete, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.job_runs import error_text
from marketlens.db.models import Filing, FilingSection
from marketlens.ingestion.parsers.items import parse_items
from marketlens.ingestion.parsers.models import ParseResult, Section

ERROR_MAX_CHARS = 1000
NUL = "\x00"
SECTION_KEY = "uq_filing_sections_filing_id"  # the unique constraint on (filing_id, item_code)

SectionKind = Literal["business", "risk_factors", "mdna", "market_risk", "financials"]
SECTION_KINDS: tuple[SectionKind, ...] = get_args(SectionKind)

_KIND_BY_ITEM_CODE: dict[str, SectionKind] = {
    "1": "business",
    "1A": "risk_factors",
    "7": "mdna",
    "7A": "market_risk",
    "8": "financials",
    "I.2": "mdna",
    "II.1A": "risk_factors",
}


# --------------------------------------------------------------------------------------
# From a result to the values to store
# --------------------------------------------------------------------------------------


def section_kind_for(item_code: str) -> SectionKind:
    """The kind of an Item, the same for both forms (spec 3.1): 10-K `7` and 10-Q `I.2` are `mdna`.

    A code the parser does not return raises ValueError.
    """
    try:
        return _KIND_BY_ITEM_CODE[item_code]
    except KeyError:
        raise ValueError(f"no section kind for Item code {item_code!r}") from None


def item_statuses(result: ParseResult) -> dict[str, dict[str, str]]:
    """What the parser concluded about every Item, for `filings.item_statuses` (spec 2.2)."""
    statuses: dict[str, dict[str, str]] = {}
    for item in result.items:
        statuses[item.item_code] = {"status": item.status}
        if item.combined_into is not None:
            statuses[item.item_code]["combined_into"] = item.combined_into
    return statuses


def _section_values(filing_id: int, section: Section) -> dict[str, object]:
    """One `filing_sections` row. Postgres cannot store NUL in text, so each one becomes a space:
    one character for one, and every offset stays right (spec 3.2)."""
    return {
        "filing_id": filing_id,
        "item_code": section.item_code,
        "section_kind": section_kind_for(section.item_code),
        "title": section.title.replace(NUL, " "),
        "text": section.text.replace(NUL, " "),
        "char_start": section.char_start,
        "char_end": section.char_end,
        "char_count": section.char_count,
        "parse_method": section.parse_method,
        "parse_confidence": section.parse_confidence,
    }


# --------------------------------------------------------------------------------------
# One filing
# --------------------------------------------------------------------------------------


def parse_file(path: Path, form_type: str) -> ParseResult:
    """Read one document and parse it. CPU work without a database, so it can run in a pool."""
    return parse_items(path.read_bytes(), form_type)


async def store_result(session: AsyncSession, filing_id: int, result: ParseResult) -> int:
    """Store one filing's sections and its parse columns (spec 3.2, step 2); returns the rows.

    Everything happens in the caller's transaction, so a reader never sees sections of two parses
    side by side. A second run with the same result leaves the same rows, with the same ids.
    """
    found = [section.item_code for section in result.sections]
    await session.execute(
        delete(FilingSection).where(
            FilingSection.filing_id == filing_id, FilingSection.item_code.not_in(found)
        )
    )
    if found:
        statement = insert(FilingSection).values(
            [_section_values(filing_id, section) for section in result.sections]
        )
        replaced = {
            column.name: column
            for column in statement.excluded
            if column.name not in ("id", "filing_id", "item_code")
        }
        await session.execute(
            statement.on_conflict_do_update(constraint=SECTION_KEY, set_=replaced)
        )
    await session.execute(
        update(Filing)
        .where(Filing.id == filing_id)
        .values(
            status="parsed",
            parser_version=result.parser_version,
            parsed_at=func.now(),
            parse_status=result.status,
            item_statuses=item_statuses(result),
            error=None,
        )
    )
    return len(found)


async def store_failure(session: AsyncSession, filing_id: int, exc: Exception) -> None:
    """Mark a filing `failed` with `<ExceptionName>: <message>` (spec 3.2).

    Sections of an earlier parse stay: they are still right for the `parser_version` they carry.
    """
    await session.execute(
        update(Filing)
        .where(Filing.id == filing_id)
        .values(status="failed", error=error_text(exc)[:ERROR_MAX_CHARS])
    )
