"""Celery tasks: the ingestion functions, a lock so a task never overlaps itself, and the daily
chain that discovers filings, downloads them and parses them.

Each ingestion function (`sync_company_master`, `discover_filings`, `download_filings`,
`parse_sections`, `ingest_company_facts`) is async, idempotent and builds and closes its own
clients, so a task is only a thin wrapper: take the lock, run the function with `asyncio.run`,
return its result as a plain dict, and record the run in `job_runs` (spec xbrl-facts.md 8.3).

What a task returns or raises decides what happens next:

- A partial result is a success. Companies that failed inside discover are listed in the result
  and logged, and the chain still goes on to download everything else.
- A domain error (the SEC blocks us, a missing User-Agent, no companies, a bad argument) raises. The
  task fails visibly and the chain stops, so download never follows a discover that went wrong.
- A transient error (the SEC unavailable after its own retries, a lost Redis or database
  connection) is retried with backoff, at most three times.
- A run that finds its own lock held is skipped, not queued and not retried.

Recording is best effort: a database that cannot take the `job_runs` row is logged and never fails
or delays the task.
"""

import asyncio
import dataclasses
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from typing import Any

import structlog
from celery import chain, shared_task
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import LockError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import (
    LOCK_PREFIX,
    TASK_DISCOVER_FILINGS,
    TASK_DOWNLOAD_FILINGS,
    TASK_INGEST_COMPANY_FACTS,
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
)
from marketlens.db.job_runs import error_text, finish_job, start_job
from marketlens.db.models import JobRun
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.company_master import sync_company_master
from marketlens.ingestion.download import DEFAULT_FORMS, download_filings
from marketlens.ingestion.edgar_client import EdgarUnavailable
from marketlens.ingestion.filings import discover_filings
from marketlens.ingestion.sections import FORMS as PARSE_FORMS
from marketlens.ingestion.sections import parse_sections
from marketlens.ingestion.xbrl import (
    DEFAULT_START_YEAR,
    JOB_COMPANY_FACTS,
    ingest_company_facts,
    refresh_company_facts,
)
from marketlens.workers.app_update import next_update
from marketlens.workers.celery_app import (
    TASK_ALERT_JOBS,
    TASK_ALERT_STALE_FILERS,
    TASK_DAILY_FILINGS,
    TASK_SYNC_COMPANY_MASTER,
    TASK_UPDATE_IF_DUE,
)
from marketlens.workers.operator_alerts import alert_jobs, alert_stale_filers

log = structlog.get_logger()

# Hard time limits, in seconds. The soft limit comes first, so a task can clean up; the lock is held
# a little past the hard limit, so a killed worker cannot keep a task locked out for long.
SYNC_TIME_LIMIT = 15 * 60
DISCOVER_TIME_LIMIT = 2 * 3600
DOWNLOAD_TIME_LIMIT = 4 * 3600
PARSE_TIME_LIMIT = 3600  # PARSE_LIMIT filings at up to a few seconds each, one at a time
FACTS_TIME_LIMIT = 11 * 60  # one company: a fetch, a few hundred thousand rows, the resolver
REFRESH_TIME_LIMIT = 10 * 60  # choosing companies and queueing their jobs
ALERT_TIME_LIMIT = 3 * 60  # one query and one message
CHECK_TIME_LIMIT = 3 * 60  # one query and publishing a chain
SOFT_LIMIT_MARGIN = 60
LOCK_MARGIN = 60

# A normal night has a handful of filings. A new PARSER_VERSION makes all of them stale, and this
# spreads them over a few nights instead of one long task; `make parse-sections` does it at once.
PARSE_LIMIT = 500

ALREADY_RUNNING = "already running"

# Only errors that a later attempt can fix are retried. EdgarBlocked is not one of them: retrying
# a block makes it worse. Bad configuration or arguments (UniverseError, NoCompaniesError, a
# ValueError) are not either, so they fail the task at once.
TRANSIENT_ERRORS = (
    EdgarUnavailable,
    RedisConnectionError,
    RedisTimeoutError,
    OperationalError,
    InterfaceError,
    ConnectionError,
    TimeoutError,
)
_RETRY: dict[str, Any] = {
    "autoretry_for": TRANSIENT_ERRORS,
    "retry_backoff": 60,
    "retry_backoff_max": 900,
    "retry_jitter": True,
    "max_retries": 3,
}


def _limits(hard: int) -> dict[str, int]:
    return {"time_limit": hard, "soft_time_limit": hard - SOFT_LIMIT_MARGIN}


# --------------------------------------------------------------------------------------
# The lock
# --------------------------------------------------------------------------------------


@contextmanager
def task_lock(settings: Settings, name: str, ttl_seconds: int) -> Iterator[bool]:
    """Try to take the lock for task `name`; yield whether this run got it.

    The lock is a Redis key with an owner token and an expiry, so only the holder can release it and
    it frees itself if the holder dies. Release happens when the block ends, however it ends.
    """
    client = Redis.from_url(str(settings.redis_url))
    try:
        lock = client.lock(LOCK_PREFIX + name, timeout=ttl_seconds)
        acquired = bool(lock.acquire(blocking=False))
        try:
            yield acquired
        finally:
            if acquired:
                try:
                    lock.release()
                except LockError:
                    # It expired while the task ran, so the task outlived its time limit.
                    log.warning("task_lock_lost", name=name)
    finally:
        client.close()


class Recorder:
    """Writes one run into `job_runs`, best effort (spec xbrl-facts.md 8.3).

    A run made by the API has a row already (`job_id`); a scheduled task has none, so its row is
    found by the Celery task id (a retry keeps the id) or created. Any failure to write is logged.
    """

    def __init__(
        self,
        settings: Settings,
        job_type: str,
        params: dict[str, Any],
        task: Any,
        job_id: int | None = None,
    ) -> None:
        self.settings, self.job_type, self.params = settings, job_type, params
        self.task, self.job_id = task, job_id

    def _write(self, action: Callable[[AsyncSession], Coroutine[Any, Any, None]]) -> None:
        async def go() -> None:
            engine = create_engine(str(self.settings.database_url))
            try:
                async with create_session_factory(engine)() as session:
                    await action(session)
                    await session.commit()
            finally:
                await engine.dispose()

        try:
            asyncio.run(go())
        except Exception:  # recording must never fail or delay the work
            log.warning("job_run_not_recorded", job_type=self.job_type, exc_info=True)

    def start(self) -> None:
        async def action(session: AsyncSession) -> None:
            job = await start_job(
                session,
                self.job_type,
                self.params,
                celery_task_id=self.task.request.id,
                attempt=(self.task.request.retries or 0) + 1,
                job_id=self.job_id,
            )
            self.job_id = job.id

        self._write(action)

    def finish(
        self, status: str, stats: dict[str, Any] | None = None, error: str | None = None
    ) -> None:
        if self.job_id is None:
            return
        job_id = self.job_id

        async def action(session: AsyncSession) -> None:
            await finish_job(session, job_id, status=status, stats=stats, error=error)

        self._write(action)

    def failed(self, exc: BaseException) -> None:
        """Close the run as failed, unless Celery is about to retry it (then it stays running)."""
        retrying = isinstance(exc, TRANSIENT_ERRORS) and (self.task.request.retries or 0) < (
            self.task.max_retries or 0
        )
        if not retrying:
            self.finish("failed", error=error_text(exc))


def stats_of(outcome: Any) -> dict[str, Any]:
    """A task's result as the plain dict that is returned and stored: `as_stats()` or `asdict`."""
    as_stats = getattr(outcome, "as_stats", None)
    stats: dict[str, Any] = as_stats() if callable(as_stats) else dataclasses.asdict(outcome)
    return stats


def run_exclusive(
    task: Any,
    name: str,
    time_limit: int,
    run: Callable[[Settings], Coroutine[Any, Any, Any]],
    *,
    job_type: str | None = None,
    params: dict[str, Any] | None = None,
    job_id: int | None = None,
) -> dict[str, Any]:
    """Run `run(settings)` under the lock for `name`, record it, and return its result as a dict.

    If another run holds the lock this one is skipped. When the task is part of a chain the rest of
    the chain is cancelled, so a download never follows a discover that did not run.
    """
    settings = get_settings()
    structlog.contextvars.bind_contextvars(task_name=name, task_id=task.request.id)
    recorder = Recorder(settings, job_type or name, params or {}, task, job_id)
    try:
        with task_lock(settings, name, time_limit + LOCK_MARGIN) as acquired:
            if not acquired:
                log.warning("task_skipped", reason=ALREADY_RUNNING)
                task.request.chain = None  # Celery's way to cancel what would follow
                recorder.start()
                recorder.finish("skipped", {"reason": ALREADY_RUNNING})
                return {"skipped": True, "reason": ALREADY_RUNNING}
            recorder.start()
            try:
                result = stats_of(asyncio.run(run(settings)))
            except BaseException as exc:
                recorder.failed(exc)
                raise
            recorder.finish("succeeded", result)
            log.info("task_finished", result=result)
            return result
    finally:
        structlog.contextvars.clear_contextvars()


# --------------------------------------------------------------------------------------
# The tasks
# --------------------------------------------------------------------------------------


@shared_task(bind=True, name=TASK_SYNC_COMPANY_MASTER, **_RETRY, **_limits(SYNC_TIME_LIMIT))
def sync_company_master_task(self: Any) -> dict[str, Any]:
    """Make `companies` match config/universe.yaml (weekly)."""
    return run_exclusive(self, TASK_SYNC_COMPANY_MASTER, SYNC_TIME_LIMIT, sync_company_master)


@shared_task(bind=True, name=TASK_DISCOVER_FILINGS, **_RETRY, **_limits(DISCOVER_TIME_LIMIT))
def discover_filings_task(self: Any) -> dict[str, Any]:
    """Insert unseen 10-K, 10-Q and 8-K filings for every universe company."""
    return run_exclusive(self, TASK_DISCOVER_FILINGS, DISCOVER_TIME_LIMIT, discover_filings)


@shared_task(bind=True, name=TASK_DOWNLOAD_FILINGS, **_RETRY, **_limits(DOWNLOAD_TIME_LIMIT))
def download_filings_task(
    self: Any, forms: list[str] | None = None, limit: int | None = None
) -> dict[str, Any]:
    """Download the primary documents of discovered filings.

    `forms` (default 10-K and 10-Q) and `limit` exist for trial runs started by hand.
    """
    chosen = DEFAULT_FORMS if forms is None else tuple(forms)
    return run_exclusive(
        self,
        TASK_DOWNLOAD_FILINGS,
        DOWNLOAD_TIME_LIMIT,
        lambda settings: download_filings(settings, forms=chosen, limit=limit),
    )


@shared_task(bind=True, name=TASK_PARSE_SECTIONS, **_RETRY, **_limits(PARSE_TIME_LIMIT))
def parse_sections_task(
    self: Any, forms: list[str] | None = None, limit: int | None = PARSE_LIMIT
) -> dict[str, Any]:
    """Parse downloaded filings that the current parser version has not parsed (`cpu` queue).

    It parses in this process (a Celery worker process may not start children), so a large
    backfill belongs to `make parse-sections`, which uses a process pool.
    """
    chosen = PARSE_FORMS if forms is None else tuple(forms)
    return run_exclusive(
        self,
        TASK_PARSE_SECTIONS,
        PARSE_TIME_LIMIT,
        lambda settings: parse_sections(settings, forms=chosen, limit=limit),
    )


def filing_steps(app: Any) -> list[Any]:
    """Discover, download and parse, as the first links of a chain: no result is passed on."""
    # Built from the running task's own app, by task name, so they run on whichever app executes it.
    names = (TASK_DISCOVER_FILINGS, TASK_DOWNLOAD_FILINGS, TASK_PARSE_SECTIONS)
    return [app.signature(name, immutable=True) for name in names]


@shared_task(bind=True, name=TASK_DAILY_FILINGS)
def daily_filings_task(self: Any) -> dict[str, str | None]:
    """Discover new filings, download them, then parse them: the daily run.

    A chain publishes each task only after the one before succeeded, so download starts once
    discover has finished and committed, and nothing follows a task that raised or was skipped.
    Parsing runs on the `cpu` queue, in another worker (spec read-api.md 3.5).
    """
    recorder = Recorder(get_settings(), TASK_DAILY_FILINGS, {}, self)
    recorder.start()
    try:
        last = chain(*filing_steps(self.app)).apply_async()
    except BaseException as exc:
        recorder.failed(exc)
        raise
    # apply_async returns the last task's result; each one's `parent` is the task before it.
    download_result = last.parent
    discover_result = download_result.parent if download_result is not None else None
    ids = {
        "discover_task_id": discover_result.id if discover_result is not None else None,
        "download_task_id": download_result.id if download_result is not None else None,
        "parse_task_id": last.id,
    }
    recorder.finish("succeeded", ids)
    return ids


@shared_task(bind=True, name=TASK_UPDATE_IF_DUE, **_limits(CHECK_TIME_LIMIT))
def update_if_due_task(self: Any) -> dict[str, Any]:
    """Start an update of the data if it is due (spec launch.md 5.3): the daily chain, then the
    figures, as its last link.

    It leaves no `job_runs` row, or every hour would add one that says nothing happened, and takes
    no lock: of two chains, the second ends at the lock of discover. It is not retried, because the
    next check comes within the hour.
    """
    decision = asyncio.run(next_update(get_settings()))
    if decision.start:
        figures = self.app.signature(
            TASK_REFRESH_COMPANY_FACTS, kwargs={"full": decision.full}, immutable=True
        )
        chain(*filing_steps(self.app), figures).apply_async()
    log.info("update_checked", **dataclasses.asdict(decision))
    return dataclasses.asdict(decision)


# --------------------------------------------------------------------------------------
# Company facts (spec xbrl-facts.md 8.4)
# --------------------------------------------------------------------------------------


def job_params(settings: Settings, job_id: int) -> dict[str, Any]:
    """The params of a `job_runs` row; a task cannot run without them, so a missing row raises."""

    async def read() -> dict[str, Any]:
        engine = create_engine(str(settings.database_url))
        try:
            async with create_session_factory(engine)() as session:
                job = await session.get(JobRun, job_id)
                if job is None:
                    raise LookupError(f"no job_runs row {job_id}")
                return dict(job.params)
        finally:
            await engine.dispose()

    return asyncio.run(read())


@shared_task(bind=True, name=TASK_INGEST_COMPANY_FACTS, **_RETRY, **_limits(FACTS_TIME_LIMIT))
def ingest_company_facts_task(self: Any, job_id: int) -> dict[str, Any]:
    """Fetch one company's facts, fill its fiscal labels and rebuild its metrics (job `job_id`)."""
    params = job_params(get_settings(), job_id)
    ticker = str(params["ticker"])
    start_year = int(params.get("start_year", DEFAULT_START_YEAR))
    return run_exclusive(
        self,
        f"facts:{ticker}",
        FACTS_TIME_LIMIT,
        lambda settings: ingest_company_facts(settings, ticker, start_year=start_year),
        job_type=JOB_COMPANY_FACTS,
        params=params,
        job_id=job_id,
    )


@shared_task(bind=True, name=TASK_REFRESH_COMPANY_FACTS, **_RETRY, **_limits(REFRESH_TIME_LIMIT))
def refresh_company_facts_task(self: Any, full: bool = False) -> dict[str, Any]:
    """Queue facts jobs for companies with a filing this week, or for all of them if `full`."""
    return run_exclusive(
        self,
        TASK_REFRESH_COMPANY_FACTS,
        REFRESH_TIME_LIMIT,
        lambda settings: refresh_company_facts(settings, full=full),
        params={"full": full},
    )


# --------------------------------------------------------------------------------------
# Alerts to the operator (spec launch.md 6)
#
# These two do not go through `run_exclusive`. They leave no `job_runs` row, or a webhook that is
# down would add a failed job every hour to the next message. They take no lock and are not retried:
# running twice repeats a message at worst, and what was not sent is found again by the next run.
# --------------------------------------------------------------------------------------


@shared_task(name=TASK_ALERT_JOBS, **_limits(ALERT_TIME_LIMIT))
def alert_jobs_task() -> dict[str, int]:
    """Report jobs that failed and concepts that changed since the last run (hourly)."""
    return {"alerted": asyncio.run(alert_jobs(get_settings()))}


@shared_task(name=TASK_ALERT_STALE_FILERS, **_limits(ALERT_TIME_LIMIT))
def alert_stale_filers_task() -> dict[str, int]:
    """Report universe companies without a new 10-K or 10-Q for too long (daily)."""
    return {"alerted": asyncio.run(alert_stale_filers(get_settings()))}
