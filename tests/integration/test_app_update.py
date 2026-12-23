"""What the app does when it is opened (spec launch.md 5): real Postgres and Redis."""

import asyncio
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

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
    TASK_DOWNLOAD_FILINGS,
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
)
from marketlens.db.job_runs import (
    INTERRUPTED,
    create_job,
    find_active_job,
    start_job,
)
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.updates import ACTIVE_FOR, DataUpdates, data_updates
from marketlens.ingestion.xbrl import JOB_COMPANY_FACTS, RefreshResult
from marketlens.workers import tasks
from marketlens.workers.app_update import NextUpdate, clear_interrupted, next_update
from marketlens.workers.celery_app import TASK_UPDATE_IF_DUE, UpdateOnOpenStep, make_celery_app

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


# --------------------------------------------------------------------------------------
# What the job history says
# --------------------------------------------------------------------------------------

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)


def hours_ago(hours: float) -> datetime:
    return NOW - timedelta(hours=hours)


def add_run(
    url: str, job_type: str, status: str, hours: float, params: dict[str, Any] | None = None
) -> None:
    """A job that was created, and if it is over ended, so many hours before NOW."""

    async def action(session: Any) -> None:
        job = await create_job(session, job_type, params or {}, status=status)
        job.created_at = hours_ago(hours)
        if status not in ("queued", "running"):
            job.finished_at = hours_ago(hours)

    run(url, action)


def read_updates(url: str) -> DataUpdates:
    async def action(session: Any) -> DataUpdates:
        return await data_updates(session, NOW)

    result: DataUpdates = run(url, action)
    return result


def test_without_a_history_there_was_no_update(migrated_database_url: str) -> None:
    assert read_updates(migrated_database_url) == DataUpdates(None, None, False, False, False)


def test_the_last_update_is_the_older_of_the_last_parsing_and_the_last_refresh(
    migrated_database_url: str,
) -> None:
    url = migrated_database_url
    add_run(url, TASK_PARSE_SECTIONS, "succeeded", 50)
    add_run(url, TASK_PARSE_SECTIONS, "succeeded", 26)
    assert read_updates(url).last_update is None  # its figures never came

    add_run(url, TASK_REFRESH_COMPANY_FACTS, "succeeded", 25.9, {"full": True})
    add_run(url, TASK_REFRESH_COMPANY_FACTS, "succeeded", 1.5, {"full": False})

    updates = read_updates(url)
    # The refresh of this morning followed no parsing (the nightly schedule starts it on its own).
    assert updates.last_update == hours_ago(26)
    assert updates.last_full_refresh == hours_ago(25.9)


def test_a_skipped_or_failed_step_is_no_update(migrated_database_url: str) -> None:
    for status in ("skipped", "failed"):
        add_run(migrated_database_url, TASK_PARSE_SECTIONS, status, 2)
        add_run(migrated_database_url, TASK_REFRESH_COMPANY_FACTS, status, 1, {"full": True})

    updates = read_updates(migrated_database_url)

    assert (updates.last_update, updates.last_full_refresh, updates.failed) == (None, None, True)


def test_a_failure_counts_until_the_next_complete_update(migrated_database_url: str) -> None:
    url = migrated_database_url
    add_run(url, TASK_PARSE_SECTIONS, "succeeded", 30)
    add_run(url, TASK_REFRESH_COMPANY_FACTS, "succeeded", 29)
    add_run(url, TASK_DISCOVER_FILINGS, "failed", 3)
    add_run(url, JOB_COMPANY_FACTS, "failed", 1)  # one company's figures are not the update
    assert read_updates(url).failed

    add_run(url, TASK_PARSE_SECTIONS, "succeeded", 2)
    add_run(url, TASK_REFRESH_COMPANY_FACTS, "succeeded", 1.9)
    assert not read_updates(url).failed


@pytest.mark.parametrize(
    ("job_type", "status", "expected"),
    [
        (TASK_DOWNLOAD_FILINGS, "running", (True, True)),
        (JOB_COMPANY_FACTS, "queued", (False, True)),
        (JOB_COMPANY_FACTS, "succeeded", (False, False)),
    ],
)
def test_running_steps_and_running_jobs_are_told_apart(
    migrated_database_url: str, job_type: str, status: str, expected: tuple[bool, bool]
) -> None:
    add_run(migrated_database_url, job_type, status, 0.1)

    updates = read_updates(migrated_database_url)

    assert (updates.step_running, updates.job_running) == expected


def test_a_job_that_stayed_running_for_ever_is_not_believed(migrated_database_url: str) -> None:
    hours = ACTIVE_FOR.total_seconds() / 3600
    add_run(migrated_database_url, TASK_DOWNLOAD_FILINGS, "running", hours + 0.1)

    assert not read_updates(migrated_database_url).job_running


# --------------------------------------------------------------------------------------
# A worker that is opened
# --------------------------------------------------------------------------------------


class Steps:
    """Stands in for the four steps and notes their order."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, broken: str = "") -> None:
        self.calls: list[str] = []
        self.full: list[bool] = []
        self.decisions: list[NextUpdate] = []
        for name in ("discover_filings", "download_filings", "parse_sections"):
            monkeypatch.setattr(tasks, name, self._step(name, broken))

        async def refresh(settings: Settings, *, full: bool = False) -> Any:
            self.calls.append("refresh_company_facts")
            self.full.append(full)
            return RefreshResult([], 0, 0)

        monkeypatch.setattr(tasks, "refresh_company_facts", refresh)

        async def decided(settings: Settings) -> NextUpdate:
            self.decisions.append(await next_update(settings))
            return self.decisions[-1]

        monkeypatch.setattr(tasks, "next_update", decided)

    def _step(self, name: str, broken: str) -> Callable[..., Any]:
        async def step(settings: Settings, **kwargs: Any) -> Any:
            self.calls.append(name)
            if name == broken:
                raise ValueError("broken on purpose")
            return RefreshResult([], 0, 0)

        return step


ALL_STEPS = ["discover_filings", "download_filings", "parse_sections", "refresh_company_facts"]


def wait_until(condition: Callable[[], bool], seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "it did not happen in time"
        time.sleep(0.05)


def opened(settings: Settings) -> Any:
    """A real worker for both queues, as the app is opened. Its own steps read the environment."""
    app = make_celery_app(settings, set_as_current=False)
    return start_worker(app, pool="solo", queues="io,cpu", perform_ping_check=False)


@pytest.fixture
def updating(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Iterator[Settings]:
    monkeypatch.setenv("UPDATE_ON_OPEN", "true")
    get_settings.cache_clear()
    yield get_settings()


def test_opening_the_app_updates_once_and_opening_it_again_does_nothing(
    monkeypatch: pytest.MonkeyPatch, updating: Settings, migrated_database_url: str
) -> None:
    steps = Steps(monkeypatch)

    def complete() -> bool:
        return any(
            job_type == TASK_REFRESH_COMPANY_FACTS and status == "succeeded"
            for job_type, status, *_ in jobs_in(migrated_database_url)
        )

    with opened(updating):
        wait_until(complete)
    assert steps.calls == ALL_STEPS
    assert steps.full == [True]  # a new install has no full refresh yet

    with opened(updating):
        wait_until(lambda: len(steps.decisions) == 2)
    assert steps.decisions[1] == NextUpdate(start=False, reason="the data is recent")
    assert steps.calls == ALL_STEPS


def test_a_failed_step_stops_the_update_and_the_history_says_so(
    monkeypatch: pytest.MonkeyPatch, updating: Settings, migrated_database_url: str
) -> None:
    steps = Steps(monkeypatch, broken="download_filings")

    def failed() -> bool:
        return any(status == "failed" for _, status, *_ in jobs_in(migrated_database_url))

    with opened(updating):
        wait_until(failed)
        time.sleep(1)  # long enough for a next step that would have run

    assert steps.calls == ["discover_filings", "download_filings"]

    async def updates(session: Any) -> DataUpdates:
        return await data_updates(session, datetime.now(UTC))

    state: DataUpdates = run(migrated_database_url, updates)
    assert (state.last_update, state.failed) == (None, True)


def test_an_app_closed_during_an_update_updates_when_it_is_opened_again(
    monkeypatch: pytest.MonkeyPatch,
    updating: Settings,
    migrated_database_url: str,
    redis: SyncRedis,
) -> None:
    leave_a_mess(migrated_database_url, redis)
    steps = Steps(monkeypatch)

    with opened(updating):
        wait_until(lambda: steps.calls == ALL_STEPS)


def test_the_development_copy_does_not_update_by_itself(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, redis: SyncRedis
) -> None:
    steps = Steps(monkeypatch)

    with opened(settings):
        time.sleep(1)

    assert (steps.decisions, steps.calls) == ([], [])


def test_the_check_is_repeated_and_a_stopped_step_leaves_no_timer(
    monkeypatch: pytest.MonkeyPatch, updating: Settings
) -> None:
    """The step alone, with stand-ins for the timer and the app: an hour is too long to wait."""
    sent: list[tuple[str, dict[str, Any]]] = []

    class App:
        def send_task(self, name: str, **options: Any) -> None:
            sent.append((name, options))

    class Entry:
        cancelled = False

        def cancel(self) -> None:
            self.cancelled = True

    class Timer:
        entries: ClassVar[list[tuple[float, Callable[..., None], tuple[Any, ...], Entry]]] = []

        def call_repeatedly(self, seconds: float, call: Any, args: tuple[Any, ...]) -> Entry:
            entry = Entry()
            self.entries.append((seconds, call, args, entry))
            return entry

    class Consumer:
        app, timer = App(), Timer()

    step = UpdateOnOpenStep(Consumer())
    step.start(Consumer())
    ((seconds, call, args, entry),) = Timer.entries
    call(*args)
    step.stop(Consumer())

    assert seconds == 3600
    assert sent == [(TASK_UPDATE_IF_DUE, {"expires": 3600})] * 2
    assert entry.cancelled
