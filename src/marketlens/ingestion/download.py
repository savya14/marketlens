"""Download: each discovered filing's primary document is fetched and recorded in `filings`.

This is step 2 of the TRD's filing pipeline (section 4). Discover (filings.py) inserted rows with
status 'discovered'; this step fetches the primary document of every eligible row, sets `raw_path`
and status 'downloaded', and records a failure as status 'failed' with the error text.

One store, no copies. EdgarClient writes every document, forever, to
`{RAW_DATA_DIR}/{cik10}/{accession_no}/{filename}`; `raw_path` is that path relative to
RAW_DATA_DIR, so the host path (data/raw) and the container path (/data/raw) both work.

A row is eligible when its company has in_universe = true (a company that left the universe, like
XOM, keeps its rows but they are never fetched), its form is one of the requested forms, and it is
'discovered' or failed at the download itself (raw_path still NULL). A filing that failed after a
successful download, in a later step, is not fetched again.

The steps are separate so most of them need neither a network nor a database:

    parse_forms / validate_forms   which forms to fetch                              (pure)
    filename_of                    primary_doc_url -> the document's file name       (pure)
    select_pending                 table -> the rows to fetch, and how many are left (database)
    download_filings               Settings -> DownloadResult: fetch and record, each filing in its
                                   own transaction, a few at a time

Run it by hand with `make download-filings ARGS="--limit 20"`, which prints the DownloadResult.
Scheduling it with Celery beat comes with the Celery step.
"""

import argparse
import asyncio
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from marketlens.core.config import Settings, get_settings
from marketlens.core.errors import MarketLensError
from marketlens.core.logging import configure_logging
from marketlens.db.models import Company, Filing
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarClient, EdgarError

log = structlog.get_logger()

# 8-K is allowed but never a default: whether 8-Ks are used in v1 is still an open PRD question.
ALLOWED_FORMS = ("10-K", "10-Q", "8-K")
DEFAULT_FORMS = ("10-K", "10-Q")

# Documents are read into memory whole (the biggest are tens of MB), so the number in flight is
# small. The shared rate limit, not this number, caps requests per second.
DEFAULT_CONCURRENCY = 4

ERROR_MAX_CHARS = 1000
FAILED_SHOWN_ON_STDERR = 10


# --------------------------------------------------------------------------------------
# Which forms
# --------------------------------------------------------------------------------------


def validate_forms(forms: Iterable[str]) -> tuple[str, ...]:
    """The forms to fetch, in the order given and without repeats; anything else is an error."""
    chosen: list[str] = []
    for form in forms:
        if form not in ALLOWED_FORMS:
            raise ValueError(f"unknown form {form!r}; choose from {', '.join(ALLOWED_FORMS)}")
        if form not in chosen:
            chosen.append(form)
    if not chosen:
        raise ValueError(f"no forms given; choose from {', '.join(ALLOWED_FORMS)}")
    return tuple(chosen)


def parse_forms(text: str) -> tuple[str, ...]:
    """`"10-K, 10-Q"` -> `("10-K", "10-Q")`."""
    return validate_forms(part.strip() for part in text.split(","))


def filename_of(primary_doc_url: str) -> str:
    """The document's file name: the last segment of the Archives URL discover stored.

    A URL that ends in a slash gives '', which EdgarClient refuses; the filing is then recorded as
    failed like any other bad input.
    """
    return primary_doc_url.rsplit("/", 1)[-1]


# --------------------------------------------------------------------------------------
# The database
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pending:
    id: int
    accession_no: str
    ticker: str
    cik: str
    primary_doc_url: str


def _eligible(forms: Sequence[str]) -> ColumnElement[bool]:
    return and_(
        Company.in_universe.is_(True),
        Filing.form_type.in_(forms),
        or_(
            Filing.status == "discovered",
            and_(Filing.status == "failed", Filing.raw_path.is_(None)),
        ),
    )


async def select_pending(
    session: AsyncSession, forms: Sequence[str], limit: int | None
) -> tuple[list[Pending], int]:
    """The filings to fetch now, and how many eligible filings that leaves for later.

    Fresh filings come before retries, so a document that keeps failing cannot use up a small
    `limit`; within each group the newest filing comes first.
    """
    eligible = _eligible(forms)
    total = await session.scalar(
        select(func.count()).select_from(Filing).join(Company).where(eligible)
    )
    statement = (
        select(Filing.id, Filing.accession_no, Company.ticker, Company.cik, Filing.primary_doc_url)
        .join(Company)
        .where(eligible)
        .order_by(Filing.status == "failed", Filing.filed_at.desc(), Filing.id)
    )
    if limit is not None:
        statement = statement.limit(limit)
    rows = [Pending(*row) for row in (await session.execute(statement)).all()]
    return rows, int(total or 0) - len(rows)


async def _record(
    session_factory: async_sessionmaker[AsyncSession],
    pending: Pending,
    *,
    status: str,
    raw_path: str | None,
    error: str | None,
) -> bool:
    """Store one filing's outcome in its own transaction; return whether a row was changed.

    The update only touches a row that is still 'discovered' or 'failed', so a filing that a later
    step has already moved on is never reset.
    """
    async with session_factory() as session:
        result = await session.execute(
            update(Filing)
            .where(Filing.id == pending.id, Filing.status.in_(("discovered", "failed")))
            .values(status=status, raw_path=raw_path, error=error)
        )
        await session.commit()
    return bool(getattr(result, "rowcount", 0))


# --------------------------------------------------------------------------------------
# The whole download
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DownloadResult:
    selected: int  # filings this run tried to fetch
    downloaded: int  # of those, documents now recorded as downloaded
    bytes_downloaded: int  # total size of the documents recorded as downloaded
    failed: list[str]  # accession numbers recorded as failed, A to Z (see filings.error)
    remaining: int  # eligible filings not tried because of `limit`


@dataclass(frozen=True)
class _Outcome:
    accession_no: str
    ok: bool
    size: int  # bytes of the document when ok


async def _download_one(
    client: EdgarClient,
    session_factory: async_sessionmaker[AsyncSession],
    raw_dir: Path,
    pending: Pending,
) -> _Outcome | None:
    """Fetch one filing's document and record the outcome.

    Returns None when the row had already been moved on by someone else. EdgarBlocked is not
    caught: a block is not this filing's fault, so its row stays 'discovered' and the run stops.
    """
    try:
        path = await client.get_filing_document(
            pending.cik, pending.accession_no, filename_of(pending.primary_doc_url)
        )
        raw_path = path.relative_to(raw_dir).as_posix()
        size = path.stat().st_size
    except EdgarBlocked:
        raise
    except (EdgarError, ValueError) as exc:
        message = f"{type(exc).__name__}: {exc}"[:ERROR_MAX_CHARS]
        recorded = await _record(
            session_factory, pending, status="failed", raw_path=None, error=message
        )
        log.error(
            "filing_download_failed",
            ticker=pending.ticker,
            accession_no=pending.accession_no,
            error=type(exc).__name__,
            detail=str(exc),
        )
        return _Outcome(pending.accession_no, ok=False, size=0) if recorded else None

    recorded = await _record(
        session_factory, pending, status="downloaded", raw_path=raw_path, error=None
    )
    log.info(
        "filing_downloaded",
        ticker=pending.ticker,
        accession_no=pending.accession_no,
        raw_path=raw_path,
        bytes=size,
    )
    return _Outcome(pending.accession_no, ok=True, size=size) if recorded else None


async def _download_all(
    client: EdgarClient,
    session_factory: async_sessionmaker[AsyncSession],
    raw_dir: Path,
    pending: Sequence[Pending],
    concurrency: int,
) -> list[_Outcome]:
    semaphore = asyncio.Semaphore(concurrency)
    outcomes: list[_Outcome] = []

    async def worker(item: Pending) -> None:
        async with semaphore:
            outcome = await _download_one(client, session_factory, raw_dir, item)
        if outcome is not None:
            outcomes.append(outcome)

    try:
        async with asyncio.TaskGroup() as group:
            for item in pending:
                group.create_task(worker(item))
    except ExceptionGroup as error:
        # The group cancels the filings still in flight when one raises. Hand the caller the
        # EdgarBlocked itself, not a group around it; anything else stays a group.
        blocked, _ = error.split(EdgarBlocked)
        if blocked is not None:
            raise blocked.exceptions[0] from None
        raise
    return outcomes


async def download_filings(
    settings: Settings,
    *,
    forms: Sequence[str] = DEFAULT_FORMS,
    limit: int | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
    transport: httpx.AsyncBaseTransport | None = None,
) -> DownloadResult:
    """Fetch the primary document of every eligible filing, up to `limit`, and record each one.

    Each filing is its own transaction, so a stopped run keeps everything finished before it.
    EdgarBlocked stops the whole run (filings not yet recorded stay 'discovered'). Any other error
    for one filing (a 404, the SEC unavailable after retries, a bad file name) is recorded on that
    filing as status 'failed' with the error text, and the run goes on. Running again fetches
    nothing that is already downloaded, and retries only the filings that failed at the download.

    `transport` replaces the HTTP transport, for tests that must not reach the SEC.
    """
    chosen = validate_forms(forms)
    if limit is not None and limit < 1:
        raise ValueError(f"limit must be at least 1, got {limit}")
    if concurrency < 1:
        raise ValueError(f"concurrency must be at least 1, got {concurrency}")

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
                pending, remaining = await select_pending(session, chosen, limit)
            outcomes = await _download_all(
                client, session_factory, settings.raw_data_dir, pending, concurrency
            )
    finally:
        await redis.aclose()
        await engine.dispose()

    return DownloadResult(
        selected=len(pending),
        downloaded=sum(1 for o in outcomes if o.ok),
        bytes_downloaded=sum(o.size for o in outcomes if o.ok),
        failed=sorted(o.accession_no for o in outcomes if not o.ok),
        remaining=remaining,
    )


# --------------------------------------------------------------------------------------
# Command line: python -m marketlens.ingestion.download
# --------------------------------------------------------------------------------------


def _forms_argument(text: str) -> tuple[str, ...]:
    try:
        return parse_forms(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    """Run the download once with settings from the environment and print the DownloadResult.

    Returns the process exit code. 0: every attempted filing was downloaded. 1: the run stopped on
    a domain error (a blocked SEC request, a missing User-Agent), reported in one line on stderr,
    or it finished with filings in `failed`, whose accession numbers (the first ten) are named on
    stderr after the result is printed; the errors are in `filings.error`. Bad options exit 2.
    Anything unexpected is not caught, so it still shows a traceback.
    """
    parser = argparse.ArgumentParser(
        prog="python -m marketlens.ingestion.download",
        description="Download the primary documents of discovered filings.",
    )
    parser.add_argument(
        "--forms",
        type=_forms_argument,
        default=DEFAULT_FORMS,
        metavar="FORMS",
        help="comma-separated forms to download, from 10-K, 10-Q, 8-K (default: 10-K,10-Q)",
    )
    parser.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        metavar="N",
        help="download at most N filings, for a trial run (default: all)",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    try:
        result = asyncio.run(download_filings(settings, forms=args.forms, limit=args.limit))
    except MarketLensError as exc:
        sys.stderr.write(f"error: {type(exc).__name__}: {exc}\n")
        return 1
    sys.stdout.write(f"{result}\n")
    if result.failed:
        shown = ", ".join(result.failed[:FAILED_SHOWN_ON_STDERR])
        more = len(result.failed) - FAILED_SHOWN_ON_STDERR
        extra = f" and {more} more" if more > 0 else ""
        sys.stderr.write(
            f"error: {len(result.failed)} downloads failed (see filings.error): {shown}{extra}\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
