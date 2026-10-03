"""Celery tasks: the three ingestion functions, a lock so a task never overlaps itself, and the
daily chain that discovers filings and then downloads them.

Each ingestion function (`sync_company_master`, `discover_filings`, `download_filings`) is async,
idempotent and builds and closes its own Redis, engine and client, so a task is only a thin wrapper:
take the lock, run the function with `asyncio.run`, return its result as a plain dict.

What a task returns or raises decides what happens next:

- A partial result is a success. Companies that failed inside discover are listed in the result
  and logged, and the chain still goes on to download everything else.
- A domain error (the SEC blocks us, a missing User-Agent, no companies, a bad argument) raises. The
  task fails visibly and the chain stops, so download never follows a discover that went wrong.
- A transient error (the SEC unavailable after its own retries, a lost Redis or database
  connection) is retried with backoff, at most three times.
- A run that finds its own lock held is skipped, not queued and not retried.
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

from marketlens.core.config import Settings, get_settings
from marketlens.ingestion.company_master import sync_company_master
from marketlens.ingestion.download import DEFAULT_FORMS, download_filings
from marketlens.ingestion.edgar_client import EdgarUnavailable
from marketlens.ingestion.filings import discover_filings
from marketlens.workers.celery_app import (
    TASK_DAILY_FILINGS,
    TASK_DISCOVER_FILINGS,
    TASK_DOWNLOAD_FILINGS,
    TASK_SYNC_COMPANY_MASTER,
)

log = structlog.get_logger()

# Hard time limits, in seconds. The soft limit comes first, so a task can clean up; the lock is held
# a little past the hard limit, so a killed worker cannot keep a task locked out for long.
SYNC_TIME_LIMIT = 15 * 60
DISCOVER_TIME_LIMIT = 2 * 3600
DOWNLOAD_TIME_LIMIT = 4 * 3600
SOFT_LIMIT_MARGIN = 60
LOCK_MARGIN = 60

LOCK_PREFIX = "marketlens:lock:"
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


def run_exclusive(
    task: Any,
    name: str,
    time_limit: int,
    run: Callable[[Settings], Coroutine[Any, Any, Any]],
) -> dict[str, Any]:
    """Run `run(settings)` under the lock for `name` and return its result as a dict.

    If another run holds the lock this one is skipped. When the task is part of a chain the rest of
    the chain is cancelled, so a download never follows a discover that did not run.
    """
    settings = get_settings()
    structlog.contextvars.bind_contextvars(task_name=name, task_id=task.request.id)
    try:
        with task_lock(settings, name, time_limit + LOCK_MARGIN) as acquired:
            if not acquired:
                log.warning("task_skipped", reason=ALREADY_RUNNING)
                task.request.chain = None  # Celery's way to cancel what would follow
                return {"skipped": True, "reason": ALREADY_RUNNING}
            result: dict[str, Any] = dataclasses.asdict(asyncio.run(run(settings)))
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


@shared_task(bind=True, name=TASK_DAILY_FILINGS)
def daily_filings_task(self: Any) -> dict[str, str | None]:
    """Discover new filings, then download them: the daily run.

    A chain publishes its second task only after the first succeeded, so download starts once
    discover has finished and committed, and not at all if discover raised or was skipped.
    """
    # Built from this task's own app, by task name, so it runs on whichever app executes it.
    discover = self.app.signature(TASK_DISCOVER_FILINGS, immutable=True)
    download = self.app.signature(TASK_DOWNLOAD_FILINGS, immutable=True)
    last = chain(discover, download).apply_async()
    return {
        "discover_task_id": last.parent.id if last.parent is not None else None,
        "download_task_id": last.id,
    }
