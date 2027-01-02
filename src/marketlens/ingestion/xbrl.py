"""Company facts: the SEC's `companyfacts` payload into `financial_facts` (spec xbrl-facts.md 4).

`flatten_company_facts` is pure: a payload in, `Fact` rows and counters of what was skipped out.
`store_facts` upserts them for one company. A period appears once per filing that reports it and
every one is kept; choosing among them is `ingestion/metrics.py`'s job (spec 6).
`ingest_company_facts` runs one company end to end: fetch, store, fiscal labels, metrics.
"""

import re
import uuid
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, NamedTuple

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy import Boolean, delete, literal_column, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from marketlens.core.config import Settings
from marketlens.core.errors import MarketLensError
from marketlens.core.queue import TASK_INGEST_COMPANY_FACTS, publish_task
from marketlens.db.job_runs import create_job, find_active_job
from marketlens.db.models import Company, Filing, FinancialFact, MetricResolved
from marketlens.db.models.financial_fact import FACT_FORMS, FACT_TAXONOMIES
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.edgar_client import EdgarClient
from marketlens.ingestion.fiscal import FillResult, fill_fiscal_periods
from marketlens.ingestion.metrics import (
    RESOLVER_VERSION,
    FilingRow,
    IdentifiedFact,
    ResolvedRow,
    ResolveResult,
    SplitTable,
    build_calendar,
    detect,
    facts_periods,
    load_concept_map,
    load_splits,
    resolve_company,
    unlisted_splits,
)

log = structlog.get_logger()

METRIC_BATCH_ROWS = 1_900  # a metrics_resolved row binds 17 parameters

DEFAULT_START_YEAR = 2019  # the year `filings` discovery starts (filings.DISCOVER_FROM)
STORE_BATCH_ROWS = 2_000  # asyncpg binds at most 32,767 parameters; a row binds 13
NATURAL_KEY = "uq_financial_facts_company_id"  # the unique constraint of 3.1

_ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}")


class FactsPayloadError(MarketLensError):
    """The payload is not a company-facts document (no `facts` mapping)."""


@dataclass(frozen=True, slots=True)
class Fact:
    """One value of the payload, flattened (spec 2); the filing_fy/fp label the filing."""

    taxonomy: str
    concept: str
    unit: str
    value: Decimal
    period_start: date | None  # None = an instant
    period_end: date
    accession_no: str
    form: str
    filed_on: date
    filing_fy: int | None
    filing_fp: str | None
    frame: str | None

    @property
    def key(self) -> tuple[str, str, str, date | None, date, str]:
        """The natural key of 3.1, without the company."""
        return (
            self.taxonomy,
            self.concept,
            self.unit,
            self.period_start,
            self.period_end,
            self.accession_no,
        )


class FlattenResult(NamedTuple):
    facts: list[Fact]
    skipped: Counter[str]  # by reason: taxonomy, form, malformed, before_start, duplicate


class StoreResult(NamedTuple):
    inserted: int
    updated: int  # an existing row whose value or frame had changed
    unchanged: int


def start_cutoff(start_year: int) -> date:
    """Facts ending before this are not kept: January 1 of the year before `start_year` (4.2)."""
    return date(start_year - 1, 1, 1)


def flatten_company_facts(payload: Mapping[str, Any], *, ended_on_or_after: date) -> FlattenResult:
    """Flatten a `companyfacts` payload into the rows we keep (spec 4.2).

    Kept: taxonomies in `FACT_TAXONOMIES`, forms in `FACT_FORMS`, periods ending on or after
    `ended_on_or_after`. A row without a numeric value, an ISO end date, an accession number, a
    form or a filing date is `malformed` and skipped, never an error. Only a payload without a
    `facts` mapping raises `FactsPayloadError`.
    """
    facts_by_taxonomy = payload.get("facts") if isinstance(payload, Mapping) else None
    if not isinstance(facts_by_taxonomy, Mapping):
        raise FactsPayloadError("company facts payload has no 'facts' mapping")
    kept: dict[tuple[Any, ...], Fact] = {}
    skipped: Counter[str] = Counter()
    for taxonomy, concepts in facts_by_taxonomy.items():
        if taxonomy not in FACT_TAXONOMIES or not isinstance(concepts, Mapping):
            skipped["taxonomy"] += _count_rows(concepts)
            continue
        for concept, body in concepts.items():
            units = body.get("units") if isinstance(body, Mapping) else None
            if not isinstance(units, Mapping):
                skipped["malformed"] += 1
                continue
            for unit, rows in units.items():
                for raw in rows if isinstance(rows, list) else ():
                    fact = _read_row(taxonomy, concept, unit, raw, ended_on_or_after, skipped)
                    if fact is None:
                        continue
                    if fact.key in kept:
                        skipped["duplicate"] += 1
                    kept[fact.key] = fact
    return FlattenResult(list(kept.values()), skipped)


def _count_rows(concepts: Any) -> int:
    if not isinstance(concepts, Mapping):
        return 1
    return sum(
        len(rows)
        for body in concepts.values()
        if isinstance(body, Mapping) and isinstance(body.get("units"), Mapping)
        for rows in body["units"].values()
        if isinstance(rows, list)
    )


def _read_row(
    taxonomy: str,
    concept: str,
    unit: str,
    raw: Any,
    cutoff: date,
    skipped: Counter[str],
) -> Fact | None:
    if not isinstance(raw, Mapping):
        skipped["malformed"] += 1
        return None
    if raw.get("form") not in FACT_FORMS:
        skipped["form"] += 1
        return None
    try:
        value = _decimal(raw["val"])
        end = date.fromisoformat(raw["end"])
        start = date.fromisoformat(raw["start"]) if raw.get("start") else None
        filed = date.fromisoformat(raw["filed"])
        accession = raw["accn"]
    except (KeyError, TypeError, ValueError):
        skipped["malformed"] += 1
        return None
    if not isinstance(accession, str) or _ACCESSION.fullmatch(accession) is None:
        skipped["malformed"] += 1
        return None
    if start is not None and start > end:
        skipped["malformed"] += 1
        return None
    if end < cutoff:
        skipped["before_start"] += 1
        return None
    fiscal_year, fiscal_period, frame = raw.get("fy"), raw.get("fp"), raw.get("frame")
    return Fact(
        taxonomy=taxonomy,
        concept=concept,
        unit=unit,
        value=value,
        period_start=start,
        period_end=end,
        accession_no=accession,
        form=raw["form"],
        filed_on=filed,
        filing_fy=fiscal_year if isinstance(fiscal_year, int) else None,
        filing_fp=fiscal_period if isinstance(fiscal_period, str) else None,
        frame=frame if isinstance(frame, str) else None,
    )


def _decimal(value: Any) -> Decimal:
    """`Decimal(str(x))` for a float (never the binary expansion), `Decimal(x)` for an int."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError("not a number")
    number = Decimal(str(value)) if isinstance(value, float) else Decimal(value)
    if not number.is_finite():
        raise ValueError("not finite")
    return number


async def store_facts(session: AsyncSession, company_id: int, facts: Sequence[Fact]) -> StoreResult:
    """Upsert one company's facts (spec 4.3); the caller owns the transaction.

    A new key is inserted; an existing one is rewritten only if its `value` or `frame` changed (the
    SEC attaches a frame to an old row later). Nothing is deleted. Batches of `STORE_BATCH_ROWS`.
    """
    inserted = updated = 0
    for first in range(0, len(facts), STORE_BATCH_ROWS):
        batch = facts[first : first + STORE_BATCH_ROWS]
        plain = insert(FinancialFact).values([_row(company_id, fact) for fact in batch])
        excluded = plain.excluded
        upsert = plain.on_conflict_do_update(
            constraint=NATURAL_KEY,
            set_={
                "value": excluded.value,
                "frame": excluded.frame,
                "filing_fy": excluded.filing_fy,
                "filing_fp": excluded.filing_fp,
                "updated_at": func.now(),
            },
            where=(
                FinancialFact.value.is_distinct_from(excluded.value)
                | FinancialFact.frame.is_distinct_from(excluded.frame)
            ),
        )
        returning = upsert.returning(literal_column("(xmax = 0)", Boolean).label("inserted"))
        flags = (await session.execute(returning)).scalars().all()
        inserted += sum(1 for flag in flags if flag)
        updated += sum(1 for flag in flags if not flag)
    return StoreResult(inserted, updated, len(facts) - inserted - updated)


def _row(company_id: int, fact: Fact) -> dict[str, Any]:
    return {
        "company_id": company_id,
        "taxonomy": fact.taxonomy,
        "concept": fact.concept,
        "unit": fact.unit,
        "value": fact.value,
        "period_start": fact.period_start,
        "period_end": fact.period_end,
        "accession_no": fact.accession_no,
        "form": fact.form,
        "filed_on": fact.filed_on,
        "filing_fy": fact.filing_fy,
        "filing_fp": fact.filing_fp,
        "frame": fact.frame,
    }


# --------------------------------------------------------------------------------------
# One company, end to end (spec 4.4, 7, 6)
# --------------------------------------------------------------------------------------


class UnknownCompanyError(MarketLensError):
    """No `companies` row has this ticker."""


@dataclass
class FactsResult:
    """What `ingest_company_facts` did, for `job_runs.stats`."""

    ticker: str
    facts_in_payload: int
    skipped: dict[str, int]
    stored: StoreResult
    fiscal: FillResult
    metric_rows: int
    no_series: list[str]
    warnings: dict[str, int]
    concept_usage: dict[str, dict[str, int]]

    def as_stats(self) -> dict[str, Any]:
        """A JSON-ready dict (ints, strings, lists): what the job row keeps."""
        return {
            "ticker": self.ticker,
            "facts_in_payload": self.facts_in_payload,
            "skipped": self.skipped,
            "stored": self.stored._asdict(),
            "fiscal": {
                "labelled_by_tags": self.fiscal.labelled_by_tags,
                "labelled_by_facts": self.fiscal.labelled_by_facts,
                "repaired": self.fiscal.repaired,
                "unlabelled": self.fiscal.unlabelled,
                "missing_document": self.fiscal.missing_document,
                "rejected": dict(self.fiscal.rejected),
                "fiscal_year_end_mismatch": self.fiscal.fiscal_year_end_mismatch,
            },
            "metric_rows": self.metric_rows,
            "no_series": self.no_series,
            "warnings": self.warnings,
            "concept_usage": self.concept_usage,
        }


async def load_identified_facts(session: AsyncSession, company_id: int) -> list[IdentifiedFact]:
    """Every stored fact of a company with its id (the resolver's input)."""
    result = await session.execute(
        select(FinancialFact).where(FinancialFact.company_id == company_id)
    )
    return [
        IdentifiedFact(
            row.id,
            Fact(
                taxonomy=row.taxonomy,
                concept=row.concept,
                unit=row.unit,
                value=row.value,
                period_start=row.period_start,
                period_end=row.period_end,
                accession_no=row.accession_no,
                form=row.form,
                filed_on=row.filed_on,
                filing_fy=row.filing_fy,
                filing_fp=row.filing_fp,
                frame=row.frame,
            ),
        )
        for row in result.scalars()
    ]


async def load_filing_rows(session: AsyncSession, company_id: int) -> list[FilingRow]:
    """A company's 10-Ks and 10-Qs as the calendar reads them (spec 6.2)."""
    result = await session.execute(
        select(
            Filing.accession_no,
            Filing.form_type,
            Filing.filing_date,
            Filing.period_of_report,
            Filing.fiscal_year,
            Filing.fiscal_period,
        ).where(Filing.company_id == company_id, Filing.form_type.in_(("10-K", "10-Q")))
    )
    return [FilingRow(*row) for row in result]


async def replace_metrics(
    session: AsyncSession, company_id: int, rows: Sequence[ResolvedRow]
) -> int:
    """Replace a company's `metrics_resolved` rows with `rows` (spec 3.2); idempotent."""
    await session.execute(delete(MetricResolved).where(MetricResolved.company_id == company_id))
    for first in range(0, len(rows), METRIC_BATCH_ROWS):
        batch = rows[first : first + METRIC_BATCH_ROWS]
        await session.execute(
            insert(MetricResolved),
            [
                {
                    "company_id": company_id,
                    "metric": r.metric,
                    "fiscal_year": r.fiscal_year,
                    "fiscal_period": r.fiscal_period,
                    "period_start": r.period_start,
                    "period_end": r.period_end,
                    "value": r.value,
                    "unit": r.unit,
                    "source_concept": r.source_concept,
                    "source_accession": r.source_accession,
                    "source_fact_ids": list(r.source_fact_ids),
                    "derivation": r.derivation,
                    "restated": r.restated,
                    "split_factor": r.split_factor,
                    "unit_scale": r.unit_scale,
                    "mixed_basis": r.mixed_basis,
                    "resolver_version": RESOLVER_VERSION,
                }
                for r in batch
            ],
        )
    return len(rows)


class UnlistedSplitError(MarketLensError):
    """The facts show a stock split that config/splits.yaml does not list (spec 6.11)."""


def check_splits(ticker: str, facts: Sequence[IdentifiedFact], table: SplitTable) -> None:
    """Raise `UnlistedSplitError` if a company's facts show a split the table lacks.

    Without the split in the table the new filings would be on a different basis from the old
    ones, so the job fails, naming the ticker and the dates, instead of storing mixed rows.
    """
    found = unlisted_splits(detect(facts_periods(ticker, facts)), table)
    if found:
        what = "; ".join(
            f"{d.multiplier:g}x with the old basis last printed on {d.last_old} and the new basis "
            f"first on {d.first_new} ({d.first_new_accession}, {d.events} periods)"
            for d in found
        )
        raise UnlistedSplitError(
            f"{ticker}: split not in config/splits.yaml: {what}; "
            "add it with its ex-date (between those dates)"
        )


async def previous_concepts(session: AsyncSession, company_id: int) -> dict[str, str]:
    """The concept most of a company's stored rows of each metric come from (spec 6.6)."""
    counted = await session.execute(
        select(MetricResolved.metric, MetricResolved.source_concept, func.count())
        .where(MetricResolved.company_id == company_id)
        .group_by(MetricResolved.metric, MetricResolved.source_concept)
    )
    best: dict[str, tuple[int, str]] = {}
    for metric, concept, rows in counted:
        if (rows, concept) > best.get(metric, (0, "")):
            best[metric] = (rows, concept)
    return {metric: concept for metric, (_, concept) in best.items()}


async def rebuild_company(
    session: AsyncSession, settings: Settings, company: Company
) -> tuple[FillResult, ResolveResult, int]:
    """Fill the fiscal labels of a company's filings, resolve its metrics and replace its rows."""
    fiscal = await fill_fiscal_periods(session, settings.raw_data_dir, company.id)
    facts = await load_identified_facts(session, company.id)
    calendar = build_calendar(await load_filing_rows(session, company.id), facts)
    concept_map = load_concept_map(settings.concept_map_file)
    splits = load_splits(settings.splits_file)
    previous = await previous_concepts(session, company.id)
    resolved = resolve_company(company.ticker, facts, calendar, concept_map, splits, previous)
    check_splits(company.ticker, facts, splits)  # before any row is replaced
    for metric, year, period, value, quarters in resolved.cumulative_refusals:
        log.warning(
            "cumulative_below_quarters",
            ticker=company.ticker,
            metric=metric,
            fiscal_year=year,
            period=period,
            value=str(value),
            sum_of_quarters=str(quarters),
        )
    for metric, (before, after) in resolved.choice_changed.items():
        log.warning(
            "concept_choice_changed", ticker=company.ticker, metric=metric, was=before, now=after
        )
    written = await replace_metrics(session, company.id, resolved.rows)
    return fiscal, resolved, written


async def ingest_company_facts(
    settings: Settings,
    ticker: str,
    *,
    start_year: int = DEFAULT_START_YEAR,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FactsResult:
    """One company: fetch its facts, store them, fill its fiscal labels, rebuild its metrics.

    One transaction for everything after the fetch, so a failure leaves nothing half-done, and a
    second run changes no row. `transport` replaces the HTTP transport, for tests.
    """
    redis = Redis.from_url(str(settings.redis_url))
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            company = (
                await session.scalars(select(Company).where(Company.ticker == ticker))
            ).one_or_none()
        if company is None:
            raise UnknownCompanyError(f"no company with ticker {ticker!r}; run the company sync")
        async with EdgarClient(
            user_agent=settings.sec_user_agent,
            redis=redis,
            cache_dir=settings.raw_data_dir,
            max_rps=settings.sec_max_rps,
            transport=transport,
        ) as client:
            payload = await client.get_company_facts(company.cik)
        flat = flatten_company_facts(payload, ended_on_or_after=start_cutoff(start_year))
        async with create_session_factory(engine)() as session:
            stored = await store_facts(session, company.id, flat.facts)
            fiscal, resolved, written = await rebuild_company(session, settings, company)
            await session.commit()
    finally:
        await redis.aclose()
        await engine.dispose()
    log.info(
        "company_facts_ingested",
        ticker=ticker,
        facts=len(flat.facts),
        inserted=stored.inserted,
        updated=stored.updated,
        metric_rows=written,
        unlabelled=fiscal.unlabelled,
    )
    return FactsResult(
        ticker=ticker,
        facts_in_payload=len(flat.facts),
        skipped=dict(flat.skipped),
        stored=stored,
        fiscal=fiscal,
        metric_rows=written,
        no_series=resolved.no_series,
        warnings=dict(resolved.warnings),
        concept_usage={m: dict(c) for m, c in resolved.concept_usage.items()},
    )


# --------------------------------------------------------------------------------------
# Queueing the work (spec 8.1, 4.4)
# --------------------------------------------------------------------------------------

JOB_COMPANY_FACTS = "company_facts"
RECENT_FILING_DAYS = 7  # the daily refresh takes companies with a filing this recent (TRD 4)


class QueuedJob(NamedTuple):
    job_id: int
    ticker: str
    status: str
    reused: bool  # a job for this company was already queued or running


async def companies_with_recent_filings(
    session: AsyncSession, today: date, days: int = RECENT_FILING_DAYS
) -> list[str]:
    """Tickers of universe companies with a 10-K or 10-Q filed in the last `days` days, A to Z."""
    since = today - timedelta(days=days)
    return list(
        (
            await session.scalars(
                select(Company.ticker)
                .join(Filing, Filing.company_id == Company.id)
                .where(
                    Company.in_universe.is_(True),
                    Filing.form_type.in_(("10-K", "10-Q")),
                    Filing.filing_date >= since,
                )
                .distinct()
                .order_by(Company.ticker)
            )
        ).all()
    )


async def queue_company_facts(
    settings: Settings,
    tickers: Sequence[str] | None,
    start_year: int,
    *,
    publish: Callable[[Settings, str, list[Any], str], None] = publish_task,
) -> list[QueuedJob]:
    """One `company_facts` job per ticker, queued; `tickers` None means the whole universe.

    A ticker that already has a queued or running job gets that job back (`reused`), not a second.
    Every ticker must be in the universe, or nothing is queued (`UnknownCompanyError` lists them).
    Jobs are committed before they are published, so a worker always finds its row.
    """
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            universe = list(
                (
                    await session.scalars(
                        select(Company.ticker)
                        .where(Company.in_universe.is_(True))
                        .order_by(Company.ticker)
                    )
                ).all()
            )
            wanted = universe if tickers is None else list(dict.fromkeys(tickers))
            unknown = sorted(set(wanted) - set(universe))
            if unknown:
                raise UnknownCompanyError(f"not in the universe: {unknown}")
            queued: list[QueuedJob] = []
            to_publish: list[tuple[int, str]] = []
            for ticker in wanted:
                active = await find_active_job(session, JOB_COMPANY_FACTS, {"ticker": ticker})
                if active is not None:
                    queued.append(QueuedJob(active.id, ticker, active.status, True))
                    continue
                task_id = str(uuid.uuid4())
                job = await create_job(
                    session,
                    JOB_COMPANY_FACTS,
                    {"ticker": ticker, "start_year": start_year},
                    celery_task_id=task_id,
                )
                queued.append(QueuedJob(job.id, ticker, job.status, False))
                to_publish.append((job.id, task_id))
            await session.commit()
    finally:
        await engine.dispose()
    for job_id, task_id in to_publish:
        publish(settings, TASK_INGEST_COMPANY_FACTS, [job_id], task_id)
    return queued


@dataclass
class RefreshResult:
    """What the scheduled refresh queued: the tickers, and how many jobs were new."""

    tickers: list[str]
    queued: int
    reused: int


async def refresh_company_facts(
    settings: Settings,
    *,
    full: bool = False,
    start_year: int = DEFAULT_START_YEAR,
    today: date | None = None,
    publish: Callable[[Settings, str, list[Any], str], None] = publish_task,
) -> RefreshResult:
    """Queue a facts job for each company with a filing in the last week, or all (spec 4.4).

    The Sunday run is `full`: amendments are not discovered, so a restated value would otherwise
    wait for the company's next 10-K or 10-Q.
    """
    tickers: list[str] | None = None
    if not full:
        engine = create_engine(str(settings.database_url))
        try:
            async with create_session_factory(engine)() as session:
                tickers = await companies_with_recent_filings(
                    session, today or datetime.now(UTC).date()
                )
        finally:
            await engine.dispose()
        if not tickers:
            return RefreshResult([], 0, 0)
    jobs = await queue_company_facts(settings, tickers, start_year, publish=publish)
    reused = sum(job.reused for job in jobs)
    return RefreshResult([job.ticker for job in jobs], len(jobs) - reused, reused)
