"""Parse sections: what the Item parser finds in a downloaded filing, stored in the database.

This is step 3 of the TRD's filing pipeline (section 4); the rules are in docs/specs/read-api.md,
section 3. `parse_items` is a pure function (bytes in, `ParseResult` out); this module feeds it the
downloaded document and keeps the result in `filing_sections` and on the filing.

    section_kind_for / item_statuses   a result -> the values to store             (pure)
    paragraph_starts                   a section and the document's blocks -> offsets (pure)
    parse_file                         path -> ParsedFiling: CPU work, no database
    store_result / store_failure       one filing's outcome, in the caller's transaction
    select_pending                     table -> the filings to parse, and how many are left
    parse_sections                     Settings -> ParseSectionsResult: parse in a process pool,
                                       store from this process, each filing in its own transaction

An upsert, not delete and insert: a section keeps its id when its filing is parsed again, so rows
that reference it (`chunks`, W5) stay valid until they are rebuilt.

Run it by hand with `make parse-sections ARGS="--limit 20"`; the `marketlens.parse_sections` task
runs it every night after the download.
"""

import argparse
import asyncio
import os
import sys
from bisect import bisect_left
from collections import Counter, deque
from collections.abc import AsyncIterator, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path
from typing import Literal, get_args

import structlog
from sqlalchemy import ColumnElement, and_, case, delete, func, or_, select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from marketlens.core.config import Settings, get_settings
from marketlens.core.logging import configure_logging
from marketlens.db.job_runs import error_text
from marketlens.db.models import Filing, FilingSection
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.parsers.items import PARSER_VERSION, parse_items
from marketlens.ingestion.parsers.models import ITEM_CODES, ParseResult, Section
from marketlens.ingestion.parsers.text import visible_text_and_blocks

log = structlog.get_logger()

FORMS = tuple(ITEM_CODES)  # the forms the parser reads: 10-K and 10-Q
ERROR_MAX_CHARS = 1000
FAILED_SHOWN_ON_STDERR = 10
POOL_WINDOW = 2  # parses in flight per worker process: one running, one waiting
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


VALUE_MAX_CHARS = 20  # a table cell with a number, a sign or a date: "$", "215,938", "Jan 25, 2026"
LABEL_MAX_CHARS = 100  # what such a cell may follow on its line; longer is prose
BULLETS = frozenset("•●▪■◦○·")


def continues_line(previous: str, block: str) -> bool:
    """Whether a block goes on the line of the one before it (spec web-pages.md 5).

    The document's blocks are paragraphs, headings and list items, but also every cell of a table
    and, in some filings, the bullet of a list item. A cell with a value follows its label, so a
    table row reads as one line; a bullet is followed by its text.
    """
    if previous in BULLETS:
        return True
    is_value = len(block) <= VALUE_MAX_CHARS and (
        any(char.isdigit() for char in block) or not any(char.isalpha() for char in block)
    )
    return is_value and block not in BULLETS and len(previous) <= LABEL_MAX_CHARS


def paragraph_starts(section: Section, block_starts: Sequence[int]) -> list[int]:
    """Where the lines of a section start, as offsets in its text; the first is always 0.

    `block_starts` are offsets in the whole document's visible text, in ascending order.
    """
    inside = block_starts[
        bisect_left(block_starts, section.char_start) : bisect_left(block_starts, section.char_end)
    ]
    offsets = [start - section.char_start for start in inside]
    if not offsets or offsets[0] != 0:
        offsets.insert(0, 0)
    starts = [0]
    previous = ""
    for position, offset in enumerate(offsets):
        end = offsets[position + 1] if position + 1 < len(offsets) else section.char_count
        block = section.text[offset:end].strip()
        if offset and not continues_line(previous, block):
            starts.append(offset)
        previous = block
    return starts


def _section_values(
    filing_id: int, section: Section, starts: Sequence[int] | None
) -> dict[str, object]:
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
        "paragraph_starts": starts,
    }


# --------------------------------------------------------------------------------------
# One filing
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ParsedFiling:
    result: ParseResult
    paragraphs: dict[str, list[int]]  # Item code -> paragraph starts, for every found section


def parse_document(document: bytes, form_type: str) -> ParsedFiling:
    """The Items of one document, and where the paragraphs of each section start.

    The blocks are read a second time here, because the parser does not return them and is frozen.
    """
    result = parse_items(document, form_type)
    _, blocks = visible_text_and_blocks(document)
    return ParsedFiling(
        result,
        {section.item_code: paragraph_starts(section, blocks) for section in result.sections},
    )


def parse_file(path: Path, form_type: str) -> ParsedFiling:
    """Read one document and parse it. CPU work without a database, so it can run in a pool."""
    return parse_document(path.read_bytes(), form_type)


async def store_result(
    session: AsyncSession,
    filing_id: int,
    result: ParseResult,
    paragraphs: Mapping[str, Sequence[int]] | None = None,
) -> int:
    """Store one filing's sections and its parse columns (spec 3.2, step 2); returns the rows.

    Everything happens in the caller's transaction, so a reader never sees sections of two parses
    side by side. A second run with the same result leaves the same rows, with the same ids.
    Without `paragraphs` the positions are stored as unknown, never left from an earlier parse:
    they would not fit the new text.
    """
    found = [section.item_code for section in result.sections]
    await session.execute(
        delete(FilingSection).where(
            FilingSection.filing_id == filing_id, FilingSection.item_code.not_in(found)
        )
    )
    if found:
        statement = insert(FilingSection).values(
            [
                _section_values(filing_id, section, (paragraphs or {}).get(section.item_code))
                for section in result.sections
            ]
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


# --------------------------------------------------------------------------------------
# Which filings
# --------------------------------------------------------------------------------------


def parse_forms(text: str) -> tuple[str, ...]:
    """`"10-K, 10-Q"` -> `("10-K", "10-Q")`; a form the parser does not read is a ValueError."""
    return validate_forms(part.strip() for part in text.split(","))


def validate_forms(forms: Iterable[str]) -> tuple[str, ...]:
    """The forms in the order given and without repeats."""
    chosen = tuple(dict.fromkeys(forms))
    unknown = [form for form in chosen if form not in FORMS]
    if unknown or not chosen:
        raise ValueError(f"unknown forms {unknown}; choose from {', '.join(FORMS)}")
    return chosen


@dataclass(frozen=True)
class Pending:
    id: int
    accession_no: str
    form_type: str
    raw_path: str


def _eligible(forms: Sequence[str], everything: bool) -> ColumnElement[bool]:
    """Not parsed by the current parser version, with a file on disk (spec 3.3)."""
    outdated = or_(
        Filing.status.in_(("downloaded", "failed")),
        Filing.parser_version.is_distinct_from(PARSER_VERSION),
    )
    return and_(
        Filing.form_type.in_(forms),
        Filing.raw_path.is_not(None),
        true() if everything else outdated,
    )


async def select_pending(
    session: AsyncSession, forms: Sequence[str], limit: int | None, *, everything: bool = False
) -> tuple[list[Pending], int]:
    """The filings to parse now, and how many eligible ones `limit` leaves for later (spec 3.3).

    New downloads come first, then filings parsed by another version, then failed ones, newest
    first in each group: a limited run always reaches tonight's filings, whatever else is waiting.
    """
    eligible = _eligible(forms, everything)
    total = await session.scalar(select(func.count()).select_from(Filing).where(eligible))
    rank = case((Filing.status == "downloaded", 0), (Filing.status == "failed", 2), else_=1)
    statement = (
        select(Filing.id, Filing.accession_no, Filing.form_type, Filing.raw_path)
        .where(eligible)
        .order_by(rank, Filing.filed_at.desc(), Filing.id)
        .limit(limit)
    )
    # raw_path is never NULL here: `_eligible` requires it.
    rows = [
        Pending(id, accession_no, form_type, str(raw_path))
        for id, accession_no, form_type, raw_path in (await session.execute(statement)).all()
    ]
    return rows, int(total or 0) - len(rows)


# --------------------------------------------------------------------------------------
# The whole run
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ParseSectionsResult:
    selected: int  # filings this run tried to parse
    parsed: int  # of those, filings now stored as parsed
    sections: int  # section rows written
    parse_status: dict[str, int]  # parsed filings by outcome: ok, partial, unsupported
    failed: list[str]  # accession numbers recorded as failed, A to Z (see filings.error)
    remaining: int  # eligible filings not tried because of `limit`


@asynccontextmanager
async def _pool(workers: int) -> AsyncIterator[ProcessPoolExecutor | None]:
    """A process pool, or None for one worker: the caller then parses in its own process.

    A Celery worker process may not start children, so the task runs with one worker. `spawn` on
    every platform: forking a process that runs an event loop and a connection pool is unsafe.
    """
    if workers == 1:
        yield None
        return
    pool = ProcessPoolExecutor(workers, mp_context=get_context("spawn"))
    try:
        yield pool
    finally:
        pool.shutdown(cancel_futures=True)


async def _parse_all(
    pool: ProcessPoolExecutor | None, raw_dir: Path, pending: Sequence[Pending], window: int
) -> AsyncIterator[tuple[Pending, ParsedFiling | OSError | ValueError]]:
    """Each filing with its result or the error its document gave, in order.

    At most `window` parses are in flight, so results do not pile up in memory while the database
    is the slower side. An error that is not about the document (a bug in the parser, a broken
    pool, Celery's time limit) is not caught: it ends the run, and finished filings stay stored.
    """

    async def parse(item: Pending) -> ParsedFiling:
        path = raw_dir / item.raw_path
        if pool is None:
            return parse_file(path, item.form_type)
        return await asyncio.get_running_loop().run_in_executor(
            pool, parse_file, path, item.form_type
        )

    running: deque[tuple[Pending, asyncio.Task[ParsedFiling]]] = deque()
    waiting = iter(pending)
    try:
        while True:
            while len(running) < window and (item := next(waiting, None)) is not None:
                running.append((item, asyncio.create_task(parse(item))))
            if not running:
                return
            item, task = running.popleft()
            outcome: ParsedFiling | OSError | ValueError
            try:
                outcome = await task
            except (OSError, ValueError) as exc:
                outcome = exc
            yield item, outcome
    finally:
        for _, task in running:
            task.cancel()


async def _store(
    session_factory: async_sessionmaker[AsyncSession],
    item: Pending,
    outcome: ParsedFiling | OSError | ValueError,
) -> int:
    """Store one filing's outcome in its own transaction; returns the section rows written."""
    async with session_factory() as session:
        if isinstance(outcome, ParsedFiling):
            written = await store_result(session, item.id, outcome.result, outcome.paragraphs)
        else:
            written = 0
            await store_failure(session, item.id, outcome)
        await session.commit()
    return written


async def parse_sections(
    settings: Settings,
    *,
    forms: Sequence[str] = FORMS,
    limit: int | None = None,
    everything: bool = False,
    workers: int = 1,
) -> ParseSectionsResult:
    """Parse every pending filing, up to `limit`, and store its sections (spec 3).

    `everything` takes filings already parsed by the current version too. Parsing runs in
    `workers` processes; only this process writes to the database. A document that cannot be read
    fails its filing and the run goes on. Running again parses nothing that is already current.
    """
    chosen = validate_forms(forms)
    if limit is not None and limit < 1:
        raise ValueError(f"limit must be at least 1, got {limit}")
    if workers < 1:
        raise ValueError(f"workers must be at least 1, got {workers}")

    engine = create_engine(str(settings.database_url))
    session_factory = create_session_factory(engine)
    sections = 0
    statuses: Counter[str] = Counter()
    failed: list[str] = []
    try:
        async with session_factory() as session:
            pending, remaining = await select_pending(session, chosen, limit, everything=everything)
        workers = min(workers, max(len(pending), 1))
        window = 1 if workers == 1 else workers * POOL_WINDOW
        async with _pool(workers) as pool:
            async for item, outcome in _parse_all(pool, settings.raw_data_dir, pending, window):
                written = await _store(session_factory, item, outcome)
                if isinstance(outcome, ParsedFiling):
                    sections += written
                    statuses[outcome.result.status] += 1
                    log.info(
                        "filing_parsed",
                        accession_no=item.accession_no,
                        sections=written,
                        parse_status=outcome.result.status,
                    )
                else:
                    failed.append(item.accession_no)
                    log.error(
                        "filing_parse_failed",
                        accession_no=item.accession_no,
                        error=type(outcome).__name__,
                        detail=str(outcome),
                    )
    finally:
        await engine.dispose()
    return ParseSectionsResult(
        selected=len(pending),
        parsed=statuses.total(),
        sections=sections,
        parse_status=dict(sorted(statuses.items())),
        failed=sorted(failed),
        remaining=remaining,
    )


# --------------------------------------------------------------------------------------
# Command line: python -m marketlens.ingestion.sections
# --------------------------------------------------------------------------------------


def default_workers() -> int:
    """Two cores are left for the database and the parent process."""
    return max(1, (os.cpu_count() or 1) - 2)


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
    """Parse once with settings from the environment and print the ParseSectionsResult.

    Returns the exit code. 0: every selected filing was parsed. 1: some are in `failed`; the first
    ten are named on stderr and the errors are in `filings.error`. Bad options exit 2. Anything
    unexpected is not caught, so it still shows a traceback.
    """
    parser = argparse.ArgumentParser(
        prog="python -m marketlens.ingestion.sections",
        description="Parse downloaded 10-K and 10-Q filings and store their sections.",
    )
    parser.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        metavar="N",
        help="parse at most N filings, for a trial run (default: all that are pending)",
    )
    parser.add_argument(
        "--forms",
        type=_forms_argument,
        default=FORMS,
        metavar="FORMS",
        help="comma-separated forms to parse, from 10-K, 10-Q (default: both)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="also parse filings that the current parser version has already parsed",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    result = asyncio.run(
        parse_sections(
            settings,
            forms=args.forms,
            limit=args.limit,
            everything=args.all,
            workers=default_workers(),
        )
    )
    sys.stdout.write(f"{result}\n")
    if result.failed:
        shown = ", ".join(result.failed[:FAILED_SHOWN_ON_STDERR])
        sys.stderr.write(f"error: {len(result.failed)} filings failed: {shown}\n")
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
