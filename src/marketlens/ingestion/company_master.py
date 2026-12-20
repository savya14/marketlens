"""Company master sync: config/universe.yaml plus the SEC ticker map become rows in `companies`.

This is the TRD's `sync_company_master` job (section 4). The universe file says which companies
we cover and their sector; the SEC ticker map says which CIK each ticker has and the company's
name. CIKs are never typed by hand: a wrong one would silently ingest another company's filings.

The steps are separate so most of them need neither a network nor a database:

    load_universe        file -> [UniverseEntry]
    resolve_universe     universe + ticker map -> [ResolvedCompany]       (pure)
    upsert_companies     [ResolvedCompany] -> rows in `companies`          (database)
    sync_company_master  Settings -> SyncResult: runs the steps above in that order, fetching
                         the ticker map with EdgarClient and committing once at the end

Run it once by hand with `make sync-companies` (or `python -m marketlens.ingestion.company_master`),
which prints the SyncResult. Scheduling it with Celery beat comes with the Celery step.
"""

import asyncio
import calendar
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Any

import httpx
import structlog
import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from redis.asyncio import Redis
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.core.logging import configure_logging
from marketlens.db.models import Company
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarClient, EdgarError

log = structlog.get_logger()

# --------------------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------------------


class CompanyMasterError(MarketLensError):
    """Base for problems found while building the company master."""


class UniverseError(CompanyMasterError):
    """The universe file is missing, unreadable or malformed."""


class UnknownTickerError(CompanyMasterError):
    """Universe tickers that the SEC ticker map does not list."""


class TickerMapError(CompanyMasterError):
    """The SEC ticker map has an entry for a universe ticker that is not in the documented shape."""


class AmbiguousTickerError(CompanyMasterError):
    """A universe ticker that the SEC ticker map lists under more than one CIK."""


class DuplicateCikError(CompanyMasterError):
    """Universe tickers that resolve to the same CIK, which `companies.cik` (unique) cannot hold."""


# --------------------------------------------------------------------------------------
# The universe file
# --------------------------------------------------------------------------------------


class UniverseEntry(BaseModel):
    """One company in config/universe.yaml: a ticker as the SEC writes it, and a GICS sector.

    Extra keys are rejected, so a hand-typed CIK fails when the file is loaded.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    # No whitespace anywhere: matching against the SEC map is exact, never "close enough".
    ticker: Annotated[str, Field(pattern=r"^\S+$")]
    sector: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def load_universe(path: Path) -> list[UniverseEntry]:
    """Read the `companies:` list from the universe file, in file order."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise UniverseError(f"universe file not found: {path}") from exc
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise UniverseError(f"universe file is not valid YAML: {path}") from exc

    companies = document.get("companies") if isinstance(document, dict) else None
    if not isinstance(companies, list) or not companies:
        raise UniverseError(f"{path} must have a non-empty 'companies' list")

    entries: list[UniverseEntry] = []
    for position, item in enumerate(companies, start=1):
        try:
            entries.append(UniverseEntry.model_validate(item))
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
            )
            raise UniverseError(f"{path}, entry {position}: {problems}") from exc

    counts = Counter(entry.ticker for entry in entries)
    repeated = sorted(ticker for ticker, count in counts.items() if count > 1)
    if repeated:
        raise UniverseError(f"{path} lists these tickers more than once: {repeated}")
    return entries


# --------------------------------------------------------------------------------------
# The SEC ticker map
# --------------------------------------------------------------------------------------


class TickerMapEntry(BaseModel):
    """One entry of the SEC's company_tickers.json.

    The shape is {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}.

    `cik_str` is an integer in this file (and in company facts), unlike the zero-padded string in
    the submissions files, so a string here means the format changed and is rejected.
    """

    model_config = ConfigDict(strict=True, extra="ignore", frozen=True)

    cik_str: Annotated[int, Field(ge=0, le=9_999_999_999)]  # must fit the 10-digit CIK column
    ticker: str
    title: str


@dataclass(frozen=True)
class ResolvedCompany:
    cik: str  # zero-padded to 10 digits, the form `companies.cik` stores
    ticker: str
    name: str  # the SEC's title for the company, as given
    sector: str  # from the universe file
    # From the company's SEC submissions file; None when it did not give a usable value.
    fiscal_year_end: str | None = None  # "MMDD"
    sic: str | None = None  # the SEC's industry code, four digits
    industry: str | None = None  # the SEC's name for that code
    exchange: str | None = None  # where this ticker is listed


# The columns above that the sync fills when the SEC gives a value, and never clears.
PROFILE_COLUMNS = ("fiscal_year_end", "sic", "industry", "exchange")


def resolve_universe(
    universe: Sequence[UniverseEntry], ticker_map: Mapping[str, Any]
) -> list[ResolvedCompany]:
    """Give every universe ticker its CIK and name from the SEC ticker map, in universe order.

    Only the map entries for universe tickers are examined, so an odd entry for some other company
    cannot break the sync, while a bad entry for one of ours is an error. Every problem is found
    before anything is returned, so the caller never writes a partial result.
    """
    wanted = {entry.ticker for entry in universe}
    candidates: dict[str, list[Any]] = {}
    for raw in ticker_map.values():
        ticker = raw.get("ticker") if isinstance(raw, dict) else None
        if ticker in wanted:
            candidates.setdefault(ticker, []).append(raw)

    missing = [e.ticker for e in universe if e.ticker not in candidates]
    if missing:
        raise UnknownTickerError(f"not in the SEC ticker map: {missing}")

    parsed: dict[str, list[TickerMapEntry]] = {}
    malformed: list[str] = []
    for ticker, raws in candidates.items():
        try:
            parsed[ticker] = [TickerMapEntry.model_validate(raw) for raw in raws]
        except ValidationError as exc:
            problems = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors())
            malformed.append(f"{ticker} ({problems})")
    if malformed:
        raise TickerMapError(f"malformed SEC ticker map entries: {malformed}")

    ambiguous = {
        ticker: sorted({entry.cik_str for entry in entries})
        for ticker, entries in parsed.items()
        if len({entry.cik_str for entry in entries}) > 1
    }
    if ambiguous:
        raise AmbiguousTickerError(f"listed under several CIKs in the SEC ticker map: {ambiguous}")

    resolved = [
        ResolvedCompany(
            cik=f"{parsed[entry.ticker][0].cik_str:010d}",
            ticker=entry.ticker,
            name=parsed[entry.ticker][0].title,
            sector=entry.sector,
        )
        for entry in universe
    ]

    by_cik: dict[str, list[str]] = {}
    for company in resolved:
        by_cik.setdefault(company.cik, []).append(company.ticker)
    shared = {cik: tickers for cik, tickers in by_cik.items() if len(tickers) > 1}
    if shared:
        raise DuplicateCikError(f"several universe tickers share one CIK: {shared}")
    return resolved


# --------------------------------------------------------------------------------------
# The profile from the submissions file (specs xbrl-facts.md 7.5, web-pages.md 4)
# --------------------------------------------------------------------------------------

_MMDD = re.compile(r"(\d{2})(\d{2})")
_SIC = re.compile(r"[0-9]{4}")


def parse_fiscal_year_end(value: Any) -> str | None:
    """The submissions file's `fiscalYearEnd` ("0930") if it is a real month and day, else None."""
    match = _MMDD.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return None
    month, day = int(match[1]), int(match[2])
    if not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(2000, month)[1]:
        return None
    return value if isinstance(value, str) else None


def parse_sic(value: Any) -> str | None:
    """The submissions file's `sic` ("3674") if it is four digits, else None."""
    return value if isinstance(value, str) and _SIC.fullmatch(value) else None


def parse_industry(value: Any) -> str | None:
    """The submissions file's `sicDescription`, with runs of spaces made one, else None."""
    return (" ".join(value.split()) or None) if isinstance(value, str) else None


def exchange_of(ticker: str, submissions: Mapping[str, Any]) -> str | None:
    """Where `ticker` is listed: the entry of `exchanges` at its position in `tickers`.

    A company can list preferred shares and notes too, some of them elsewhere (JPMorgan has nine
    tickers), so the first exchange is not always ours. Lists of different lengths cannot be
    matched up and give None.
    """
    tickers, exchanges = submissions.get("tickers"), submissions.get("exchanges")
    if not (isinstance(tickers, list) and isinstance(exchanges, list)):
        return None
    if len(tickers) != len(exchanges) or ticker not in tickers:
        return None
    exchange = exchanges[tickers.index(ticker)]
    return exchange if isinstance(exchange, str) and exchange else None


def with_profile(company: ResolvedCompany, submissions: Mapping[str, Any]) -> ResolvedCompany:
    """The company with what its submissions file says about it."""
    return replace(
        company,
        fiscal_year_end=parse_fiscal_year_end(submissions.get("fiscalYearEnd")),
        sic=parse_sic(submissions.get("sic")),
        industry=parse_industry(submissions.get("sicDescription")),
        exchange=exchange_of(company.ticker, submissions),
    )


async def add_profiles(
    client: EdgarClient, resolved: Sequence[ResolvedCompany]
) -> list[ResolvedCompany]:
    """Give each company the profile in its submissions file (cached by the client).

    What is missing or odd stays None and is logged, as is a file that cannot be read; a block
    (403) still stops everything.
    """
    found: list[ResolvedCompany] = []
    for company in resolved:
        try:
            submissions = await client.get_submissions(company.cik)
        except EdgarBlocked:
            raise
        except EdgarError as exc:
            log.warning("company_profile_unavailable", ticker=company.ticker, error=str(exc))
            found.append(company)
            continue
        profiled = with_profile(company, submissions)
        missing = [column for column in PROFILE_COLUMNS if getattr(profiled, column) is None]
        if missing:
            log.warning("company_profile_incomplete", ticker=company.ticker, missing=missing)
        found.append(profiled)
    return found


# --------------------------------------------------------------------------------------
# The database
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SyncResult:
    inserted: int  # companies that were not in the table
    updated: int  # companies with at least one column out of date
    unchanged: int  # companies that already matched, and were not written to
    deactivated: int  # companies no longer in the universe file, now in_universe = false


def _profile(company: ResolvedCompany) -> dict[str, str]:
    """The profile columns that the SEC gave a value for."""
    values = {column: getattr(company, column) for column in PROFILE_COLUMNS}
    return {column: value for column, value in values.items() if value is not None}


def _bring_up_to_date(row: Company, company: ResolvedCompany) -> bool:
    """Set the columns this sync owns; return whether any of them changed."""
    wanted = {
        "ticker": company.ticker,
        "name": company.name,
        "sector": company.sector,
        "in_universe": True,
        **_profile(company),
    }
    changed = False
    for column, value in wanted.items():
        if getattr(row, column) != value:
            setattr(row, column, value)
            changed = True
    return changed


async def upsert_companies(
    session: AsyncSession, resolved: Sequence[ResolvedCompany]
) -> SyncResult:
    """Make `companies` match the resolved universe, writing only what differs.

    - A company is found by CIK, so a ticker change (FB to META) updates its row in place.
    - The profile columns (PROFILE_COLUMNS) are written when the SEC gave a value and never
      cleared, so one bad submissions file does not empty a page.
    - Companies that were in the universe but are no longer listed get in_universe = false.
      Rows are never deleted: filings will refer to them.
    - Running it again changes nothing, and issues no UPDATE.

    It flushes but does not commit; the caller owns the transaction.
    """
    if not resolved:
        raise ValueError("refusing to sync an empty universe: it would deactivate every company")
    wanted = {company.cik: company for company in resolved}
    if len(wanted) != len(resolved):
        raise ValueError("the same CIK is listed twice in the resolved universe")

    rows = (
        await session.scalars(
            select(Company).where(or_(Company.cik.in_(list(wanted)), Company.in_universe.is_(True)))
        )
    ).all()
    existing = {row.cik: row for row in rows}

    inserted = updated = unchanged = 0
    for cik, company in wanted.items():
        row = existing.get(cik)
        if row is None:
            session.add(
                Company(
                    cik=cik,
                    ticker=company.ticker,
                    name=company.name,
                    sector=company.sector,
                    in_universe=True,
                    **_profile(company),
                )
            )
            inserted += 1
        elif _bring_up_to_date(row, company):
            updated += 1
        else:
            unchanged += 1

    deactivated = 0
    for row in rows:
        if row.cik not in wanted and row.in_universe:
            row.in_universe = False
            deactivated += 1

    await (
        session.flush()
    )  # a ticker that belongs to another company fails here, uq_companies_ticker
    return SyncResult(inserted, updated, unchanged, deactivated)


# --------------------------------------------------------------------------------------
# The whole sync
# --------------------------------------------------------------------------------------


async def sync_company_master(
    settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
) -> SyncResult:
    """Make `companies` match config/universe.yaml, with CIKs and names from the SEC.

    The steps run cheapest first, so a mistake costs as little as possible: a bad universe file or
    a missing User-Agent fails before any request, and a bad ticker map fails before the database
    is touched. Nothing is written until the one commit at the end; any error leaves `companies`
    exactly as it was.

    The ticker map comes through the disk cache (24 hours), so a second run within a day does not
    contact the SEC. `transport` replaces the HTTP transport, for tests that must not reach the SEC.
    """
    universe = load_universe(settings.universe_file)

    redis = Redis.from_url(str(settings.redis_url))
    engine = create_engine(str(settings.database_url))
    try:
        async with EdgarClient(
            user_agent=settings.sec_user_agent,
            redis=redis,
            cache_dir=settings.raw_data_dir,
            max_rps=settings.sec_max_rps,
            transport=transport,
        ) as client:
            ticker_map = await client.get_ticker_map()
            resolved = resolve_universe(universe, ticker_map)
            resolved = await add_profiles(client, resolved)

        async with create_session_factory(engine)() as session:
            result = await upsert_companies(session, resolved)
            await session.commit()
    finally:
        await redis.aclose()
        await engine.dispose()

    log.info(
        "company_master_synced",
        inserted=result.inserted,
        updated=result.updated,
        unchanged=result.unchanged,
        deactivated=result.deactivated,
    )
    return result


# --------------------------------------------------------------------------------------
# Command line: python -m marketlens.ingestion.company_master
# --------------------------------------------------------------------------------------


def main() -> int:
    """Run the sync once with settings from the environment and print the SyncResult.

    Returns the process exit code: 0 on success, 1 when the sync stops on a domain error (an
    unknown ticker, a blocked SEC request, a missing User-Agent), which is reported in one line on
    stderr. Anything unexpected is not caught, so it still shows a traceback.
    """
    settings = get_settings()
    configure_logging(settings.log_level)
    try:
        result = asyncio.run(sync_company_master(settings))
    except MarketLensError as exc:
        sys.stderr.write(f"error: {type(exc).__name__}: {exc}\n")
        return 1
    sys.stdout.write(f"{result}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
