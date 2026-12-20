"""Filings and the text of their sections (spec read-api.md 5.3).

    GET /v1/filings                              the latest filings of the universe
    GET /v1/filings/{accession}                  one filing and what the parser found in it
    GET /v1/filings/{accession}/sections/{item}  a window of one section's text (ADR-014)

`list_filings` is also what the company pages use (`routers/companies.py`).
"""

from bisect import bisect_left
from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Row, Select, and_, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.api.caching import (
    CACHE_CONTROL,
    SECTION_MAX_AGE,
    cache_publicly,
    etag_matches,
    strong_etag,
)
from marketlens.api.deps import SessionDep
from marketlens.api.lookups import is_storable, not_found
from marketlens.api.pagination import (
    DEFAULT_LIMIT,
    CursorParam,
    LimitParam,
    date_key,
    decode_cursor,
    split_page,
)
from marketlens.api.problems import problem_responses
from marketlens.api.rate_limit import limit_public_reads
from marketlens.db.models import Company, Filing, FilingSection
from marketlens.ingestion.parsers.models import (
    ITEM_CODES,
    ItemStatus,
    ParseMethod,
    ParseStatus,
)
from marketlens.ingestion.sections import SectionKind

FormType = Literal["10-K", "10-Q", "8-K"]
# What a list shows when no form is asked for: an 8-K has no document or sections here yet, and
# there are three of them for every periodic report (spec 5.2).
PERIODIC_FORMS: tuple[FormType, ...] = ("10-K", "10-Q")
DEFAULT_WINDOW = 20_000
MAX_WINDOW = 100_000
# Part of every section ETag. Raise it when the fields of `SectionWindow` change, or a client
# would be told that its copy of the old shape is still current.
SECTION_SHAPE = "2"

router = APIRouter(
    prefix="/v1/filings",
    tags=["filings"],
    dependencies=[Depends(limit_public_reads), Depends(cache_publicly)],
    responses=problem_responses(
        {422: "A parameter is out of range", 429: "Over the rate limit; see `Retry-After`"}
    ),
)

AccessionPath = Annotated[
    str, Path(description="Accession number, with dashes", examples=["0000320193-25-000079"])
]


class FilingItem(BaseModel):
    """One filing in a list."""

    model_config = ConfigDict(from_attributes=True)

    accession_no: str = Field(examples=["0000320193-25-000079"])
    ticker: str = Field(examples=["AAPL"])
    company_name: str | None = Field(examples=["Apple Inc."])
    form_type: str = Field(examples=["10-K"])
    filing_date: date
    period_of_report: date | None = Field(description="End of the period the filing covers")
    fiscal_year: int | None = Field(examples=[2025])
    fiscal_period: str | None = Field(description="FY, Q1, Q2 or Q3", examples=["FY"])
    parse_status: ParseStatus | None = Field(
        description="Whether the Items the form requires were found; null until parsed"
    )
    sec_url: str = Field(description="The document on sec.gov")


class FilingsPage(BaseModel):
    filings: list[FilingItem]
    next_cursor: str | None = Field(description="Pass it as `cursor`; null on the last page")


class ItemState(BaseModel):
    """What the parser concluded about one Item (item-parser.md section 2)."""

    status: ItemStatus
    combined_into: str | None = Field(
        default=None, description="With status `combined`: the Item that holds the text"
    )


class SectionSummary(BaseModel):
    """One stored section without its text."""

    model_config = ConfigDict(from_attributes=True)

    item_code: str = Field(examples=["1A"])
    section_kind: SectionKind
    title: str = Field(description="The heading as printed", examples=["Risk Factors"])
    char_count: int
    parse_method: ParseMethod
    parse_confidence: float = Field(description="0.5 to 1")


class FilingDetail(FilingItem):
    item_statuses: dict[str, ItemState] | None = Field(
        description="Every Item the form can have, by code; null until the filing is parsed"
    )
    sections: list[SectionSummary] = Field(description="In document order")


class SectionWindow(BaseModel):
    """A window of one section's text."""

    accession_no: str
    item_code: str
    section_kind: SectionKind
    title: str
    parse_method: ParseMethod
    parse_confidence: float
    text: str
    offset: int = Field(description="Where the window starts, in characters")
    length: int = Field(description="Characters in `text`")
    total_chars: int = Field(description="Characters in the whole section")
    next_offset: int | None = Field(description="Where the next window starts; null at the end")
    paragraph_starts: list[int] | None = Field(
        description=(
            "Where lines start, as positions in `text`, which has no line breaks of its own. "
            "Without a 0 the window starts inside a line. Null when they are not known"
        ),
        examples=[[0, 22, 431]],
    )


# --------------------------------------------------------------------------------------
# Lists
# --------------------------------------------------------------------------------------


def filing_items() -> Select[*tuple[Any, ...]]:
    """The columns of a `FilingItem`, for filings of universe companies.

    Named columns, not whole rows: a list has no use for `item_statuses` or the file path.
    """
    return (
        select(
            Filing.id,
            Filing.accession_no,
            Company.ticker,
            Company.name.label("company_name"),
            Filing.form_type,
            Filing.filing_date,
            Filing.period_of_report,
            Filing.fiscal_year,
            Filing.fiscal_period,
            Filing.parse_status,
            Filing.primary_doc_url.label("sec_url"),
        )
        .join(Company, Company.id == Filing.company_id)
        .where(Company.in_universe)
    )


def position(row: Row[*tuple[Any, ...]]) -> tuple[str, int]:
    """Where a filing sits in the newest-first order, for the cursor."""
    return row.filing_date.isoformat(), row.id


async def list_filings(
    session: AsyncSession,
    *,
    forms: Sequence[str] = PERIODIC_FORMS,
    company_id: int | None = None,
    filed_from: date | None = None,
    filed_to: date | None = None,
    cursor: str | None = None,
    limit: int = DEFAULT_LIMIT,
) -> FilingsPage:
    """One page of filings, newest first by filing date, then id (spec 4, "Pagination")."""
    query = filing_items().where(Filing.form_type.in_(forms))
    if company_id is not None:
        query = query.where(Filing.company_id == company_id)
    if filed_from is not None:
        query = query.where(Filing.filing_date >= filed_from)
    if filed_to is not None:
        query = query.where(Filing.filing_date <= filed_to)
    if cursor is not None:
        after = decode_cursor(cursor, date_key)
        query = query.where(tuple_(Filing.filing_date, Filing.id) < after)
    query = query.order_by(Filing.filing_date.desc(), Filing.id.desc()).limit(limit + 1)
    page, next_cursor = split_page((await session.execute(query)).all(), limit, position)
    return FilingsPage(
        filings=[FilingItem.model_validate(row) for row in page], next_cursor=next_cursor
    )


def forms_for(form: FormType | None) -> Sequence[str]:
    return PERIODIC_FORMS if form is None else (form,)


@router.get(
    "",
    response_model=FilingsPage,
    summary="Latest filings",
    responses=problem_responses({400: "The cursor is not one this API returned"}),
)
async def latest_filings(
    session: SessionDep,
    form: Annotated[
        FormType | None, Query(description="One form; 10-K and 10-Q when omitted")
    ] = None,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
) -> FilingsPage:
    """The latest filings of every company in the universe, newest first."""
    return await list_filings(session, forms=forms_for(form), cursor=cursor, limit=limit)


# --------------------------------------------------------------------------------------
# One filing
# --------------------------------------------------------------------------------------


def unknown_filing(accession: str) -> Exception:
    return not_found(f"no filing {accession[:40]!r} of a company in the universe")


@router.get(
    "/{accession}",
    response_model=FilingDetail,
    summary="One filing and its sections",
    responses=problem_responses({404: "No such filing"}),
)
async def get_filing(accession: AccessionPath, session: SessionDep) -> FilingDetail:
    """A filing, the status of each Item, and its sections without their text.

    An Item whose status is not `found` has no section: `by_reference` means that its text is in
    another document, `combined` that another Item holds it.
    """
    if not is_storable(accession):
        raise unknown_filing(accession)
    query = filing_items().add_columns(Filing.item_statuses).where(Filing.accession_no == accession)
    filing = (await session.execute(query)).one_or_none()
    if filing is None:
        raise unknown_filing(accession)
    sections = await session.execute(
        select(
            FilingSection.item_code,
            FilingSection.section_kind,
            FilingSection.title,
            FilingSection.char_count,
            FilingSection.parse_method,
            FilingSection.parse_confidence,
        )
        .where(FilingSection.filing_id == filing.id)
        .order_by(FilingSection.char_start)
    )
    return FilingDetail(
        **FilingItem.model_validate(filing).model_dump(),
        item_statuses=filing.item_statuses,
        sections=[SectionSummary.model_validate(row) for row in sections],
    )


# --------------------------------------------------------------------------------------
# A window of a section
# --------------------------------------------------------------------------------------


def why_no_section(form_type: str, item: str, statuses: dict[str, dict[str, str]] | None) -> str:
    """Why a filing has no text for an Item: the `detail` of the 404 (spec 5.3)."""
    codes = ITEM_CODES.get(form_type)
    if codes is None:
        return f"sections are read from 10-K and 10-Q filings, not from {form_type} filings"
    if item not in codes:
        return f"a {form_type} has no Item {item[:20]!r} here; it can have {', '.join(codes)}"
    if statuses is None:
        return "this filing has not been parsed yet"
    state = statuses.get(item, {"status": "not_found"})
    match state["status"]:
        case "pointer":
            return f"Item {item} only points to another part of this document (pointer)"
        case "by_reference":
            return f"Item {item} is incorporated by reference from another document (by_reference)"
        case "combined":
            return f"Item {item} is combined into Item {state['combined_into']} (combined)"
        case _:
            return f"the parser did not find Item {item} in this filing (not_found)"


def starts_in_window(starts: list[int] | None, offset: int, length: int) -> list[int] | None:
    """The line starts inside a window, counted from the window's first character."""
    if starts is None:
        return None
    inside = starts[bisect_left(starts, offset) : bisect_left(starts, offset + length)]
    return [start - offset for start in inside]


@router.get(
    "/{accession}/sections/{item}",
    response_model=SectionWindow,
    summary="A window of a section's text",
    responses={
        200: {
            "headers": {
                "ETag": {
                    "description": "Version of this window; send it back in `If-None-Match`",
                    "schema": {"type": "string"},
                }
            }
        },
        304: {"description": "The text has not changed since the `ETag` in `If-None-Match`"},
        **problem_responses({404: "No such filing, or the Item has no text; `detail` says why"}),
    },
)
async def get_section(
    accession: AccessionPath,
    item: Annotated[str, Path(description="Item code as stored", examples=["1A", "7", "I.2"])],
    response: Response,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0, description="First character of the window")] = 0,
    length: Annotated[
        int, Query(ge=1, le=MAX_WINDOW, description="Characters wanted")
    ] = DEFAULT_WINDOW,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Any:
    """Part of one section, cut in the database: a section can be a million characters long.

    Follow `next_offset` until it is null to read all of it. The text never changes for a given
    parser version, so a window may be cached for a day and has a strong `ETag`.
    """
    if not (is_storable(accession) and is_storable(item)):
        raise unknown_filing(accession)
    found = (
        await session.execute(
            select(
                Filing.form_type,
                Filing.parser_version,
                Filing.item_statuses,
                FilingSection.id.label("section_id"),
                FilingSection.section_kind,
                FilingSection.title,
                FilingSection.char_count,
                FilingSection.parse_method,
                FilingSection.parse_confidence,
            )
            .join(Company, Company.id == Filing.company_id)
            .outerjoin(
                FilingSection,
                and_(FilingSection.filing_id == Filing.id, FilingSection.item_code == item),
            )
            .where(Filing.accession_no == accession, Company.in_universe)
        )
    ).one_or_none()
    if found is None:
        raise unknown_filing(accession)
    if found.section_id is None:
        raise not_found(why_no_section(found.form_type, item, found.item_statuses))

    etag = strong_etag(SECTION_SHAPE, accession, item, found.parser_version, offset, length)
    headers = {"ETag": etag, "Cache-Control": CACHE_CONTROL.format(SECTION_MAX_AGE)}
    if etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)  # the text was never read
    response.headers.update(headers)

    text, starts = "", None
    if offset < found.char_count:  # also keeps a huge offset away from SQL's 32-bit integer
        window = func.substr(FilingSection.text, offset + 1, length)  # SQL counts from 1
        query = select(window, FilingSection.paragraph_starts).where(
            FilingSection.id == found.section_id
        )
        text, starts = (await session.execute(query)).one()
    end = offset + len(text)
    return SectionWindow(
        accession_no=accession,
        item_code=item,
        section_kind=found.section_kind,
        title=found.title,
        parse_method=found.parse_method,
        parse_confidence=found.parse_confidence,
        text=text,
        offset=offset,
        length=len(text),
        total_chars=found.char_count,
        next_offset=end if text and end < found.char_count else None,
        paragraph_starts=starts_in_window(starts, offset, len(text)),
    )
