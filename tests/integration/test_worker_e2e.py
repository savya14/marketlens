"""A real Celery worker on a real Redis broker, running the daily chain (TRD section 10: Celery
chains run eagerly, plus one test with a real worker).

The worker runs in a thread of this process, so replacing the ingestion functions with fakes
that record their calls works. Everything else is real: the queue the tasks are routed to, the JSON
serialization, the result backend, the chain, the lock, and the cancellation of the chain.

The worker uses its own Redis database (5), and the tests never flush it: flushing would delete
the queue bindings the worker registered at startup, and messages would then go nowhere.
"""

import time
from collections.abc import Iterator
from typing import Any

import pytest
from celery import Celery
from celery.contrib.testing.worker import start_worker
from celery.result import AsyncResult
from redis import Redis as SyncRedis

from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import (
    LOCK_PREFIX,
    TASK_DISCOVER_FILINGS,
    TASK_DOWNLOAD_FILINGS,
    TASK_PARSE_SECTIONS,
)
from marketlens.ingestion.company_master import SyncResult
from marketlens.ingestion.download import DownloadResult
from marketlens.ingestion.edgar_client import EdgarBlocked
from marketlens.ingestion.filings import DiscoverResult
from marketlens.ingestion.sections import ParseSectionsResult
from marketlens.workers import tasks
from marketlens.workers.celery_app import (
    TASK_DAILY_FILINGS,
    TASK_SYNC_COMPANY_MASTER,
    make_celery_app,
)

USER_AGENT = "MarketLens tests@marketlens.test"
DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
WAIT = 30  # seconds to wait for a result before the test fails

DISCOVER_OK = DiscoverResult(
    companies=50,
    inserted=7,
    already_known=6670,
    amendments_skipped=0,
    pages_fetched=2,
    pages_skipped=1,
    failed=[],
    no_annual_report=[],
)
DOWNLOAD_OK = DownloadResult(
    selected=7, downloaded=7, bytes_downloaded=21_000_000, failed=[], remaining=0
)
PARSE_OK = ParseSectionsResult(
    selected=7, parsed=7, sections=24, parse_status={"ok": 7}, failed=[], remaining=0
)


@pytest.fixture(scope="module")
def worker_redis_url(redis_url: str) -> str:
    return redis_url.rsplit("/", 1)[0] + "/5"


@pytest.fixture(scope="module")
def worker_app(worker_redis_url: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Celery]:
    mp = pytest.MonkeyPatch()
    mp.setenv("DATABASE_URL", DATABASE_URL)
    mp.setenv("REDIS_URL", worker_redis_url)
    mp.setenv("SEC_USER_AGENT", USER_AGENT)
    mp.chdir(tmp_path_factory.mktemp("worker"))
    get_settings.cache_clear()
    settings = Settings(
        _env_file=None,
        database_url=DATABASE_URL,
        redis_url=worker_redis_url,
        sec_user_agent=USER_AGENT,
    )
    app = make_celery_app(settings, set_as_current=False)
    try:
        with start_worker(
            app, pool="solo", queues="io,cpu", perform_ping_check=False, loglevel="WARNING"
        ):
            yield app
    finally:
        get_settings.cache_clear()
        mp.undo()


@pytest.fixture(autouse=True)
def redis(worker_redis_url: str, worker_app: Celery) -> Iterator[SyncRedis]:
    """No task lock is held at the start or the end of a test (tests that hold one on purpose)."""
    client = SyncRedis.from_url(worker_redis_url)
    names = (
        TASK_SYNC_COMPANY_MASTER,
        TASK_DISCOVER_FILINGS,
        TASK_DOWNLOAD_FILINGS,
        TASK_PARSE_SECTIONS,
    )
    for name in names:
        client.delete(LOCK_PREFIX + name)  # only our locks; never flushdb (see the module doc)
    yield client
    for name in names:
        client.delete(LOCK_PREFIX + name)
    client.close()


class Recorder:
    """Stands in for the ingestion functions and records the order they were called in."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.download_kwargs: list[dict[str, Any]] = []
        self.discover_outcome: Any = DISCOVER_OK

    async def sync(self, settings: Settings) -> SyncResult:
        self.calls.append("sync")
        return SyncResult(inserted=0, updated=0, unchanged=50, deactivated=0)

    async def discover(self, settings: Settings) -> DiscoverResult:
        self.calls.append("discover")
        if isinstance(self.discover_outcome, BaseException):
            raise self.discover_outcome
        result: DiscoverResult = self.discover_outcome
        return result

    async def download(self, settings: Settings, **kwargs: Any) -> DownloadResult:
        self.calls.append("download")
        self.download_kwargs.append(kwargs)
        return DOWNLOAD_OK

    async def parse(self, settings: Settings, **kwargs: Any) -> ParseSectionsResult:
        self.calls.append("parse")
        return PARSE_OK


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    fake = Recorder()
    monkeypatch.setattr(tasks, "sync_company_master", fake.sync)
    monkeypatch.setattr(tasks, "discover_filings", fake.discover)
    monkeypatch.setattr(tasks, "download_filings", fake.download)
    monkeypatch.setattr(tasks, "parse_sections", fake.parse)
    return fake


def result_of(app: Celery, task_id: str) -> AsyncResult:
    return AsyncResult(task_id, app=app)


def wait_for(app: Celery, task_id: str, *, propagate: bool = True) -> Any:
    """Poll the stored result of a task until it is there, and return it.

    Not `AsyncResult.get()`: with the Redis backend that subscribes to a channel and misses a result
    stored before it subscribed, which is what happens to tasks the worker itself chained.
    """
    result = result_of(app, task_id)
    deadline = time.monotonic() + WAIT
    while not result.ready():
        if time.monotonic() > deadline:
            raise TimeoutError(f"task {task_id} did not finish within {WAIT} s")
        time.sleep(0.1)
    return result.get(propagate=propagate)


def run_daily(app: Celery) -> dict[str, str]:
    """Start the daily task through the broker and return the ids of the three chained tasks."""
    ids: dict[str, str] = wait_for(app, app.send_task(TASK_DAILY_FILINGS).id)
    return ids


def settle() -> None:
    """Long enough for a task that was going to run to have run; used to show one did not."""
    time.sleep(2)


# --------------------------------------------------------------------------------------
# The daily chain
# --------------------------------------------------------------------------------------


def test_discover_download_and_parse_run_in_that_order(
    worker_app: Celery, recorder: Recorder
) -> None:
    ids = run_daily(worker_app)

    discover = wait_for(worker_app, ids["discover_task_id"])
    download = wait_for(worker_app, ids["download_task_id"])
    parse = wait_for(worker_app, ids["parse_task_id"])

    assert recorder.calls == ["discover", "download", "parse"]
    assert discover["inserted"] == 7
    assert download["downloaded"] == 7
    assert parse["parsed"] == 7 and parse["parse_status"] == {"ok": 7}


def test_a_partial_discover_still_leads_to_a_download(
    worker_app: Celery, recorder: Recorder
) -> None:
    recorder.discover_outcome = DiscoverResult(
        companies=48,
        inserted=3,
        already_known=6000,
        amendments_skipped=0,
        pages_fetched=1,
        pages_skipped=0,
        failed=["PLTR", "XOM"],
        no_annual_report=["XOM"],
    )

    ids = run_daily(worker_app)
    discover = wait_for(worker_app, ids["discover_task_id"])
    wait_for(worker_app, ids["parse_task_id"])

    assert discover["failed"] == ["PLTR", "XOM"]
    assert recorder.calls == ["discover", "download", "parse"]


def test_a_blocked_discover_stops_the_chain_and_download_never_runs(
    worker_app: Celery, recorder: Recorder, redis: SyncRedis
) -> None:
    recorder.discover_outcome = EdgarBlocked("SEC refused the request", status_code=403)

    ids = run_daily(worker_app)
    wait_for(worker_app, ids["discover_task_id"], propagate=False)
    settle()

    assert result_of(worker_app, ids["discover_task_id"]).state == "FAILURE"
    assert recorder.calls == ["discover"]  # the download function never ran
    # Celery marks what was left of the chain as failed, without running it.
    assert result_of(worker_app, ids["download_task_id"]).state == "FAILURE"
    assert result_of(worker_app, ids["parse_task_id"]).state == "FAILURE"
    assert redis.exists(LOCK_PREFIX + TASK_DISCOVER_FILINGS) == 0


def test_a_discover_that_is_skipped_for_its_lock_cancels_the_download(
    worker_app: Celery, recorder: Recorder, redis: SyncRedis
) -> None:
    holder = redis.lock(LOCK_PREFIX + TASK_DISCOVER_FILINGS, timeout=60)
    assert holder.acquire(blocking=False)  # another discover is running

    ids = run_daily(worker_app)
    discover = wait_for(worker_app, ids["discover_task_id"])
    settle()

    assert discover == {"skipped": True, "reason": "already running"}
    assert recorder.calls == []
    # Download must not follow a discover that did not run, or it would work on partial data.
    assert result_of(worker_app, ids["download_task_id"]).state == "PENDING"
    assert redis.exists(LOCK_PREFIX + TASK_DISCOVER_FILINGS) == 1  # the other run still holds it


def test_a_second_daily_run_while_a_download_is_running_skips_its_download(
    worker_app: Celery, recorder: Recorder, redis: SyncRedis
) -> None:
    holder = redis.lock(LOCK_PREFIX + TASK_DOWNLOAD_FILINGS, timeout=60)
    assert holder.acquire(blocking=False)  # yesterday's download is still going

    ids = run_daily(worker_app)
    wait_for(worker_app, ids["discover_task_id"])
    download = wait_for(worker_app, ids["download_task_id"])

    settle()
    # Discover ran and the download was skipped; the run that holds the lock will parse.
    assert recorder.calls == ["discover"]
    assert download == {"skipped": True, "reason": "already running"}


# --------------------------------------------------------------------------------------
# Triggering by hand: what `make run-task` / `celery call --kwargs` send
# --------------------------------------------------------------------------------------


def test_a_task_started_by_name_with_json_arguments_runs_with_them(
    worker_app: Celery, recorder: Recorder
) -> None:
    sent = worker_app.send_task(TASK_DOWNLOAD_FILINGS, kwargs={"limit": 3, "forms": ["10-K"]})

    result = wait_for(worker_app, sent.id)

    assert result["downloaded"] == 7
    assert recorder.download_kwargs == [{"forms": ("10-K",), "limit": 3}]


def test_each_task_can_be_started_alone(worker_app: Celery, recorder: Recorder) -> None:
    wait_for(worker_app, worker_app.send_task(TASK_SYNC_COMPANY_MASTER).id)
    wait_for(worker_app, worker_app.send_task(TASK_DISCOVER_FILINGS).id)

    assert recorder.calls == ["sync", "discover"]  # and no download followed the discover
    settle()
    assert recorder.calls == ["sync", "discover"]


def test_results_are_kept_in_the_backend_for_a_day(
    worker_app: Celery, recorder: Recorder, worker_redis_url: str
) -> None:
    sent = worker_app.send_task(TASK_SYNC_COMPANY_MASTER)
    wait_for(worker_app, sent.id)

    with SyncRedis.from_url(worker_redis_url) as client:
        ttl = client.ttl(f"celery-task-meta-{sent.id}")

    assert 0 < ttl <= 24 * 3600
