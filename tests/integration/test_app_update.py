"""What the app does when it is opened (spec launch.md 5): real Postgres and Redis."""

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from celery.contrib.testing.worker import start_worker
from redis import Redis as SyncRedis
from sqlalchemy import text
from structlog.testing import capture_logs

from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import (
    CPU_QUEUE,
    IO_QUEUE,
    LOCK_PREFIX,
    TASK_DISCOVER_FILINGS,
    TASK_PARSE_SECTIONS,
)
from marketlens.db.job_runs import INTERRUPTED, create_job, find_active_job, start_job
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.xbrl import JOB_COMPANY_FACTS
from marketlens.workers.app_update import clear_interrupted
from marketlens.workers.celery_app import make_celery_app

USER_AGENT = "MarketLens tests@marketlens.test"
FACTS_LOCK = "facts:NVDA"


@pytest.fixture(autouse=True)
def settings(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str, redis_url: str, tmp_path: Path
) -> Iterator[Settings]:
    monkeypatch.setenv("DATABASE_URL", migrated_database_url)
    monkeypatch.setenv("REDIS_URL", redis_url)
    monkeypatch.setenv("SEC_USER_AGENT", USER_AGENT)
    monkeypatch.chdir(tmp_path)  # Settings reads ./.env
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def redis(redis_url: str) -> Iterator[SyncRedis]:
    client = SyncRedis.from_url(redis_url, decode_responses=True)
    client.flushdb()
    yield client
    client.flushdb()
    client.close()


def run(url: str, action: Any) -> Any:
    """Run `action(session)` in its own event loop and commit; the code under test does the same."""

    async def go() -> Any:
        engine = create_engine(url)
        try:
            async with create_session_factory(engine)() as session:
                result = await action(session)
                await session.commit()
                return result
        finally:
            await engine.dispose()

    return asyncio.run(go())


def add_jobs(url: str, *jobs: tuple[str, str]) -> None:
    async def action(session: Any) -> None:
        for job_type, status in jobs:
            await create_job(session, job_type, {"ticker": "NVDA"}, status=status)

    run(url, action)


def jobs_in(url: str) -> list[tuple[Any, ...]]:
    async def action(session: Any) -> list[tuple[Any, ...]]:
        rows = await session.execute(
            text(
                "select job_type, status, error, finished_at is not null from job_runs order by id"
            )
        )
        return [tuple(row) for row in rows]

    result: list[tuple[Any, ...]] = run(url, action)
    return result


def leave_a_mess(url: str, redis: SyncRedis) -> None:
    """What a closed app leaves: unfinished jobs and locks of both queues, and finished jobs."""
    add_jobs(
        url,
        (TASK_DISCOVER_FILINGS, "running"),
        (TASK_PARSE_SECTIONS, "running"),
        (JOB_COMPANY_FACTS, "queued"),
        (JOB_COMPANY_FACTS, "running"),
        (JOB_COMPANY_FACTS, "succeeded"),
        (TASK_DISCOVER_FILINGS, "skipped"),
    )
    for name in (TASK_DISCOVER_FILINGS, TASK_PARSE_SECTIONS, FACTS_LOCK):
        redis.set(LOCK_PREFIX + name, "a worker that is gone")


def test_the_io_worker_closes_its_own_unfinished_jobs_and_locks_and_nothing_else(
    settings: Settings, migrated_database_url: str, redis: SyncRedis
) -> None:
    leave_a_mess(migrated_database_url, redis)
    redis.set("edgar:blocked", "1")  # not a lock: a block must outlive a restart

    with capture_logs() as logs:
        clear_interrupted(settings, {IO_QUEUE})

    assert jobs_in(migrated_database_url) == [
        (TASK_DISCOVER_FILINGS, "failed", INTERRUPTED, True),
        (TASK_PARSE_SECTIONS, "running", None, False),
        (JOB_COMPANY_FACTS, "failed", INTERRUPTED, True),
        (JOB_COMPANY_FACTS, "failed", INTERRUPTED, True),
        (JOB_COMPANY_FACTS, "succeeded", None, False),
        (TASK_DISCOVER_FILINGS, "skipped", None, False),
    ]
    assert set(redis.scan_iter()) == {LOCK_PREFIX + TASK_PARSE_SECTIONS, "edgar:blocked"}
    assert [(e["event"], e["jobs"], e["locks"]) for e in logs] == [
        ("interrupted_jobs_cleared", 3, 2)
    ]


def test_the_cpu_worker_closes_only_the_parsing(
    settings: Settings, migrated_database_url: str, redis: SyncRedis
) -> None:
    leave_a_mess(migrated_database_url, redis)

    clear_interrupted(settings, {CPU_QUEUE})

    failed = [
        job_type for job_type, status, *_ in jobs_in(migrated_database_url) if status == "failed"
    ]
    assert failed == [TASK_PARSE_SECTIONS]
    assert set(redis.scan_iter()) == {LOCK_PREFIX + TASK_DISCOVER_FILINGS, LOCK_PREFIX + FACTS_LOCK}


def test_a_company_whose_message_was_lost_can_get_a_new_job(
    settings: Settings, migrated_database_url: str
) -> None:
    add_jobs(migrated_database_url, (JOB_COMPANY_FACTS, "queued"))

    async def active(session: Any) -> Any:
        return await find_active_job(session, JOB_COMPANY_FACTS, {"ticker": "NVDA"})

    assert run(migrated_database_url, active) is not None

    clear_interrupted(settings, {IO_QUEUE})

    assert run(migrated_database_url, active) is None


def test_a_job_whose_message_survived_runs_as_if_it_had_not_been_closed(
    settings: Settings, migrated_database_url: str
) -> None:
    add_jobs(migrated_database_url, (JOB_COMPANY_FACTS, "queued"))
    clear_interrupted(settings, {IO_QUEUE})

    async def start(session: Any) -> int:
        row = await session.execute(text("select id from job_runs"))
        job = await start_job(
            session, JOB_COMPANY_FACTS, {}, celery_task_id="t", attempt=1, job_id=row.scalar_one()
        )
        return int(job.id)

    run(migrated_database_url, start)

    assert jobs_in(migrated_database_url) == [(JOB_COMPANY_FACTS, "running", None, False)]


def test_nothing_to_clear_says_nothing(settings: Settings) -> None:
    with capture_logs() as logs:
        clear_interrupted(settings, {IO_QUEUE, CPU_QUEUE})

    assert logs == []


def test_a_database_that_does_not_answer_does_not_stop_the_worker(settings: Settings) -> None:
    broken = settings.model_copy(
        update={"database_url": "postgresql+asyncpg://nobody:x@localhost:1/none"}
    )

    with capture_logs() as logs:
        clear_interrupted(broken, {IO_QUEUE})

    assert [e["event"] for e in logs] == ["interrupted_jobs_not_cleared"]


def test_a_real_worker_clears_its_queue_when_it_starts(
    settings: Settings, migrated_database_url: str, redis: SyncRedis
) -> None:
    leave_a_mess(migrated_database_url, redis)
    app = make_celery_app(settings, set_as_current=False)

    with start_worker(app, pool="solo", queues=IO_QUEUE, perform_ping_check=False):
        statuses = [status for _, status, *_ in jobs_in(migrated_database_url)]

    assert statuses == ["failed", "running", "failed", "failed", "succeeded", "skipped"]
