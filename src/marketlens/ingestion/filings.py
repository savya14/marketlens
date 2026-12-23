"""Filing discovery: each company's SEC submissions become `filings` rows with status 'discovered'.

This is step 1 of the TRD's filing pipeline (section 4). For every company with in_universe = true
it reads the submissions JSON (`filings.recent` plus the extra pages under `filings.files`) and
inserts the 10-K, 10-Q and 8-K filings it has not seen. Downloading comes later.

The steps are separate so most of them need neither a network nor a database:

    select_pages      extra-page list + cutoff -> which pages to fetch              (pure)
    parse_candidates  one block of submissions columns -> [FilingCandidate]         (pure)
    insert_new_filings  [FilingCandidate] -> rows in `filings`                      (database)
    companies_without_annual_report  -> tickers with no stored 10-K since the cutoff (database)
    discover_filings  Settings -> DiscoverResult: all of the above for every company, with the
                      submissions from EdgarClient and one commit per company

Run it once by hand with `make discover-filings` (or `python -m marketlens.ingestion.filings`),
which prints the DiscoverResult. Scheduling it with Celery beat comes with the Celery step.

The cutoff is a filing date, not a fiscal year: `fiscal_year` is NULL at this stage, and
`filingFrom` / `filingTo` of the extra pages are filing dates too. See DISCOVER_FROM.
"""

import asyncio
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import structlog
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.core.logging import configure_logging
from marketlens.db.models import Company, Filing
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.edgar_client import (
    EdgarBlocked,
    EdgarClient,
    EdgarError,
    EdgarUnavailable,
)

log = structlog.get_logger()

# PRD FR-1.2: filings "from fiscal 2020 onward". Fiscal years are not known yet, so the cutoff is a
# filing date, with a year of margin. The earliest fiscal-2020 filing for any company is a
# January-year-end company's Q1 10-Q (NVIDIA's, for the quarter ended 2019-04-28, was filed in
# 2019), so a cutoff of 2020-01-01 would lose it, and filtering on `period_of_report` would also
# drop Apple's Q1 fiscal 2020 10-Q (period 2019-12-28). The price: a few extra fiscal-2019 filings.
DISCOVER_FROM = date(2019, 1, 1)

# A submissions page lists the filing dates it covers (filingFrom, filingTo), but the header is not
# exact: in real data a page with filingTo 2025-09-30 held rows dated 2025-10-01. A page is skipped
# only when it ends more than this long before the cutoff; every fetched row is still checked
# against the cutoff on its own filingDate.
PAGE_MARGIN = timedelta(days=7)

# So many companies in a row without an answer mean that there is no connection, or no SEC.
UNANSWERED_LIMIT = 3

WANTED_FORMS = frozenset({"10-K", "10-Q", "8-K"})
# Amendments are left out (see the decision log) but counted, so the loss is visible.
AMENDMENT_FORMS = frozenset({"10-K/A", "10-Q/A", "8-K/A"})

INSERT_BATCH = 500  # rows per INSERT statement, far below the driver's parameter limit

_REQUIRED_COLUMNS = (
    "accessionNumber",
    "form",
    "filingDate",
    "acceptanceDateTime",
    "reportDate",
    "primaryDocument",
)
_ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{filename}"


# --------------------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------------------


class FilingsError(MarketLensError):
    """Base for problems found while discovering filings."""


class SubmissionsError(FilingsError):
    """A submissions payload is not in the documented shape, or a wanted row in it is malformed."""


class NoCompaniesError(FilingsError):
    """There are no companies with in_universe = true to discover filings for."""


# --------------------------------------------------------------------------------------
# Choosing pages
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PageSelection:
    fetch: list[str]  # page names to fetch, in the SEC's order
    skipped: int  # pages that end too long before the cutoff to hold anything wanted


def select_pages(files: Sequence[Mapping[str, Any]], since: date) -> PageSelection:
    """Pick the extra submissions pages that can hold filings on or after `since`.

    A page is skipped only when its `filingTo` is more than PAGE_MARGIN before `since`. A page whose
    range is missing or unreadable is fetched: skipping on a guess could lose filings.
    """
    fetch: list[str] = []
    skipped = 0
    for entry in files:
        name = entry.get("name") if isinstance(entry, Mapping) else None
        if not isinstance(name, str) or not name:
            raise SubmissionsError(f"an entry of filings.files has no page name: {entry!r}")
        ends = _read_date(entry.get("filingTo"))
        if ends is not None and ends + PAGE_MARGIN < since:
            skipped += 1
        else:
            fetch.append(name)
    return PageSelection(fetch, skipped)


def _read_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


# --------------------------------------------------------------------------------------
# Reading one block of submissions columns
# --------------------------------------------------------------------------------------


class _SubmissionRow(BaseModel):
    """One filing as the submissions columns describe it, checked before it can be stored."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    accession_no: str = Field(alias="accessionNumber", pattern=r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
    form_type: str = Field(alias="form")
    filing_date: date = Field(alias="filingDate")
    filed_at: AwareDatetime = Field(alias="acceptanceDateTime")
    period_of_report: date | None = Field(alias="reportDate")
    # The download step passes this to EdgarClient, which refuses names with '/', '\' or '..'.
    primary_document: str = Field(alias="primaryDocument", pattern=r"^[^/\\]+$")

    @field_validator("primary_document")
    @classmethod
    def _no_parent_directory(cls, value: str) -> str:
        if ".." in value:
            raise ValueError("must not contain '..'")
        return value

    @field_validator("period_of_report", mode="before")
    @classmethod
    def _blank_means_none(cls, value: Any) -> Any:
        return None if value == "" else value

    @field_validator("filing_date", "filed_at", "period_of_report", mode="before")
    @classmethod
    def _dates_are_text(cls, value: Any) -> Any:
        # Without this, pydantic would read a number as a Unix timestamp and store a wrong date.
        if value is not None and not isinstance(value, str):
            raise ValueError("must be text like 2024-11-01")
        return value


@dataclass(frozen=True)
class FilingCandidate:
    accession_no: str
    form_type: str
    filing_date: date
    filed_at: datetime  # acceptance time, timezone-aware
    period_of_report: date | None
    primary_doc_url: str


@dataclass(frozen=True)
class ParsedBlock:
    candidates: list[FilingCandidate]
    amendments_skipped: int  # 10-K/A, 10-Q/A and 8-K/A on or after the cutoff


def parse_candidates(arrays: Mapping[str, Any], cik: str, since: date) -> ParsedBlock:
    """Turn the parallel columns of `filings.recent` (or of an extra page) into candidates.

    Only the three wanted forms on or after `since` are read in full, so a malformed row for any
    other form, or from before the cutoff, cannot stop the run. A malformed wanted row raises
    SubmissionsError naming its accession number.
    """
    columns = _columns(arrays)
    forms = columns["form"]
    cutoff = since.isoformat()
    candidates: list[FilingCandidate] = []
    amendments_skipped = 0

    for index, form in enumerate(forms):
        if form in WANTED_FORMS:
            filed_on = columns["filingDate"][index]
            if not isinstance(filed_on, str):
                raise SubmissionsError(_describe(columns, index, "filingDate is not text"))
            if _read_date(filed_on) is None:
                raise SubmissionsError(_describe(columns, index, f"bad filingDate {filed_on!r}"))
            if filed_on < cutoff:  # ISO dates sort as text
                continue
            candidates.append(_candidate(columns, index, cik))
        elif form in AMENDMENT_FORMS:
            filed_on = columns["filingDate"][index]
            if isinstance(filed_on, str) and filed_on >= cutoff:
                amendments_skipped += 1
    return ParsedBlock(candidates, amendments_skipped)


def _columns(arrays: Mapping[str, Any]) -> dict[str, list[Any]]:
    if not isinstance(arrays, Mapping):
        raise SubmissionsError("the filing columns are missing")
    columns: dict[str, list[Any]] = {}
    for name in _REQUIRED_COLUMNS:
        values = arrays.get(name)
        if not isinstance(values, list):
            raise SubmissionsError(f"filing column {name!r} is missing or not a list")
        columns[name] = values
    if len({len(values) for values in columns.values()}) != 1:
        raise SubmissionsError("filing columns have different lengths")
    return columns


def _candidate(columns: Mapping[str, list[Any]], index: int, cik: str) -> FilingCandidate:
    raw = {name: values[index] for name, values in columns.items()}
    try:
        row = _SubmissionRow.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors())
        raise SubmissionsError(_describe(columns, index, problems)) from exc
    return FilingCandidate(
        accession_no=row.accession_no,
        form_type=row.form_type,
        filing_date=row.filing_date,
        filed_at=row.filed_at,
        period_of_report=row.period_of_report,
        primary_doc_url=_ARCHIVES_URL.format(
            cik=int(cik),
            accession=row.accession_no.replace("-", ""),
            filename=row.primary_document,
        ),
    )


def _describe(columns: Mapping[str, list[Any]], index: int, problem: str) -> str:
    return f"filing {columns['accessionNumber'][index]!r} ({columns['form'][index]}): {problem}"


# --------------------------------------------------------------------------------------
# The database
# --------------------------------------------------------------------------------------


async def insert_new_filings(
    session: AsyncSession, company_id: int, candidates: Sequence[FilingCandidate]
) -> int:
    """Insert the candidates whose accession number is not in `filings`; return how many were new.

    `ON CONFLICT DO NOTHING` never updates a row that exists, so a filing already marked
    'downloaded' is never reset to 'discovered', and running it again inserts nothing. A filing
    that exists under another company (one with co-registrants lists the same accession number
    under each) is left with the company that got there first.

    It flushes but does not commit; the caller owns the transaction.
    """
    inserted = 0
    for start in range(0, len(candidates), INSERT_BATCH):
        batch = candidates[start : start + INSERT_BATCH]
        statement = (
            insert(Filing)
            .values(
                [
                    {
                        "company_id": company_id,
                        "accession_no": c.accession_no,
                        "form_type": c.form_type,
                        "filing_date": c.filing_date,
                        "filed_at": c.filed_at,
                        "period_of_report": c.period_of_report,
                        "primary_doc_url": c.primary_doc_url,
                        "status": "discovered",
                    }
                    for c in batch
                ]
            )
            .on_conflict_do_nothing(index_elements=["accession_no"])
            .returning(Filing.accession_no)
        )
        inserted += len((await session.execute(statement)).all())
    return inserted


async def companies_without_annual_report(session: AsyncSession, since: date) -> list[str]:
    """Tickers, A to Z, of universe companies with no stored 10-K filed on or after `since`.

    It looks at the table, not at one run, so it reports the same companies until the cause is
    fixed. A 10-K/A does not count: amendments are not stored.
    """
    has_annual_report = (
        select(Filing.id)
        .where(
            Filing.company_id == Company.id,
            Filing.form_type == "10-K",
            Filing.filing_date >= since,
        )
        .exists()
    )
    tickers = await session.scalars(
        select(Company.ticker)
        .where(Company.in_universe.is_(True), ~has_annual_report)
        .order_by(Company.ticker)
    )
    return list(tickers)


# --------------------------------------------------------------------------------------
# The whole discovery
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DiscoverResult:
    """What a run did. Counts cover the companies that succeeded; `failed` lists the others.

    `no_annual_report` is a data-quality check, not a count: universe companies with no stored 10-K
    since the cutoff. It is the sign of a wrong CIK (a ticker that moved to a new parent after a
    reorganization keeps its old history under the predecessor's CIK) or of a company too new for
    the universe rule.
    """

    companies: int  # companies discovered without error
    inserted: int  # filings that were not in the table
    already_known: int  # wanted filings that already were
    amendments_skipped: int  # 10-K/A, 10-Q/A and 8-K/A in range, deliberately not stored
    pages_fetched: int  # extra submissions pages read
    pages_skipped: int  # extra pages passed over because they end before the cutoff
    failed: list[str]  # tickers skipped after an error, in the order they were tried
    no_annual_report: list[str]  # universe tickers, A to Z, with no 10-K on or after the cutoff


@dataclass(frozen=True)
class _CompanyOutcome:
    inserted: int
    already_known: int
    amendments_skipped: int
    pages_fetched: int
    pages_skipped: int


async def _discover_company(
    client: EdgarClient,
    session_factory: async_sessionmaker[AsyncSession],
    company: Company,
    since: date,
) -> _CompanyOutcome:
    """Read one company's submissions and insert what is new, in one transaction.

    Everything is read and checked before the first insert, so a company that fails leaves nothing
    behind.
    """
    submissions = await client.get_submissions(company.cik)
    block = submissions.get("filings")
    recent = block.get("recent") if isinstance(block, dict) else None
    if recent is None:
        raise SubmissionsError("the submissions have no filings.recent")
    files = block.get("files", []) if isinstance(block, dict) else []
    if not isinstance(files, list):
        raise SubmissionsError("filings.files is not a list")

    selection = select_pages(files, since)
    parsed = [parse_candidates(recent, company.cik, since)]
    for name in selection.fetch:
        page = await client.get_submissions_page(company.cik, name)
        parsed.append(parse_candidates(page, company.cik, since))

    candidates = [c for block_ in parsed for c in block_.candidates]
    async with session_factory() as session:
        inserted = await insert_new_filings(session, company.id, candidates)
        await session.commit()
    return _CompanyOutcome(
        inserted=inserted,
        already_known=len(candidates) - inserted,
        amendments_skipped=sum(p.amendments_skipped for p in parsed),
        pages_fetched=len(selection.fetch),
        pages_skipped=selection.skipped,
    )


async def discover_filings(
    settings: Settings,
    *,
    since: date = DISCOVER_FROM,
    transport: httpx.AsyncBaseTransport | None = None,
) -> DiscoverResult:
    """Insert every unseen 10-K, 10-Q and 8-K filed on or after `since`, for each universe company.

    Companies are handled one at a time, each in its own transaction. If the SEC blocks us
    (EdgarBlocked) the whole run stops at once, and the companies already done stay committed. Any
    other error for one company (the SEC unavailable after retries, a 404, a malformed row) is
    logged with its ticker, that company is skipped and listed in `failed`, and the run goes on.
    Running again picks up where it left off: filings already stored are not inserted twice.

    The run also stops, with the EdgarUnavailable, when the SEC does not answer for
    `UNANSWERED_LIMIT` companies in a row. Without internet it would otherwise go through all of
    them for minutes and then end as a success that read nothing.

    Afterwards every universe company without a stored 10-K on or after `since` is logged as a
    warning and listed in `no_annual_report`.

    `transport` replaces the HTTP transport, for tests that must not reach the SEC.
    """
    redis = Redis.from_url(str(settings.redis_url))
    engine = create_engine(str(settings.database_url))
    session_factory = create_session_factory(engine)
    try:
        async with EdgarClient(
            user_agent=settings.sec_user_agent,
            redis=redis,
            cache_dir=settings.raw_data_dir,
            max_rps=settings.sec_max_rps,
            transport=transport,
        ) as client:
            async with session_factory() as session:
                companies = (
                    await session.scalars(
                        select(Company)
                        .where(Company.in_universe.is_(True))
                        .order_by(Company.ticker)
                    )
                ).all()
            if not companies:
                raise NoCompaniesError(
                    "no companies with in_universe = true; run `make sync-companies` first"
                )

            outcomes: list[_CompanyOutcome] = []
            failed: list[str] = []
            unanswered = 0  # companies in a row
            for company in companies:
                try:
                    outcome = await _discover_company(client, session_factory, company, since)
                except EdgarBlocked:
                    raise
                except (EdgarError, SubmissionsError) as exc:
                    log.error(
                        "filings_discovery_failed",
                        ticker=company.ticker,
                        error=type(exc).__name__,
                        detail=str(exc),
                    )
                    failed.append(company.ticker)
                    unanswered = unanswered + 1 if isinstance(exc, EdgarUnavailable) else 0
                    if unanswered == min(UNANSWERED_LIMIT, len(companies)):
                        raise
                    continue
                unanswered = 0
                outcomes.append(outcome)
                log.info(
                    "filings_discovered",
                    ticker=company.ticker,
                    inserted=outcome.inserted,
                    already_known=outcome.already_known,
                    amendments_skipped=outcome.amendments_skipped,
                    pages_fetched=outcome.pages_fetched,
                    pages_skipped=outcome.pages_skipped,
                )

        # Companies that failed were not fully read, so "no 10-K" would mislead; they are already
        # reported in `failed`.
        async with session_factory() as session:
            without_annual_report = await companies_without_annual_report(session, since)
        no_annual_report = [t for t in without_annual_report if t not in failed]
        for ticker in no_annual_report:
            log.warning("filings_no_annual_report", ticker=ticker, since=since.isoformat())
    finally:
        await redis.aclose()
        await engine.dispose()

    return DiscoverResult(
        companies=len(outcomes),
        inserted=sum(o.inserted for o in outcomes),
        already_known=sum(o.already_known for o in outcomes),
        amendments_skipped=sum(o.amendments_skipped for o in outcomes),
        pages_fetched=sum(o.pages_fetched for o in outcomes),
        pages_skipped=sum(o.pages_skipped for o in outcomes),
        failed=failed,
        no_annual_report=no_annual_report,
    )


# --------------------------------------------------------------------------------------
# Command line: python -m marketlens.ingestion.filings
# --------------------------------------------------------------------------------------


def main() -> int:
    """Run discovery once with settings from the environment and print the DiscoverResult.

    Returns the process exit code. 0: every company was discovered and has a 10-K. 1: the run
    stopped on a domain error (a blocked SEC request, a missing User-Agent, no companies), reported
    in one line on stderr, or it finished with companies in `failed` or `no_annual_report`, which
    are named on stderr after the result is printed. Anything unexpected is not caught, so it still
    shows a traceback.
    """
    settings = get_settings()
    configure_logging(settings.log_level)
    try:
        result = asyncio.run(discover_filings(settings))
    except MarketLensError as exc:
        sys.stderr.write(f"error: {type(exc).__name__}: {exc}\n")
        return 1
    sys.stdout.write(f"{result}\n")
    if result.failed:
        names = ", ".join(result.failed)
        sys.stderr.write(f"error: discovery failed for {names} (see the log)\n")
    if result.no_annual_report:
        names = ", ".join(result.no_annual_report)
        sys.stderr.write(
            f"error: no 10-K since {DISCOVER_FROM} for {names}; check that the ticker's CIK is the "
            "company's own filer (a reorganization can leave the history under a predecessor)\n"
        )
    return 1 if result.failed or result.no_annual_report else 0


if __name__ == "__main__":
    raise SystemExit(main())
