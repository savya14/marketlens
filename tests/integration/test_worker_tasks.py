"""The task lock and the task wrappers, against a real Redis, run in-process with `.apply()`.

The three ingestion functions are replaced by fakes that record their calls, so these tests are
about what the wrappers add: the lock, the result as a dict, the retry classes, and the skip.
"""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from redis import Redis as SyncRedis
from sqlalchemy.exc import OperationalError
from structlog.testing import capture_logs

from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import LOCK_PREFIX, TASK_DISCOVER_FILINGS, TASK_DOWNLOAD_FILINGS
from marketlens.ingestion.company_master import SyncResult
from marketlens.ingestion.download import DEFAULT_FORMS, DownloadResult
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarUnavailable
from marketlens.ingestion.filings import DiscoverResult
from marketlens.workers import tasks
from marketlens.workers.celery_app import TASK_SYNC_COMPANY_MASTER
from marketlens.workers.tasks import task_lock

USER_AGENT = "MarketLens tests@marketlens.test"
DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"

SYNC = SyncResult(inserted=1, updated=2, unchanged=47, deactivated=0)
DISCOVER = DiscoverResult(
    companies=49,
    inserted=12,
    already_known=6600,
    amendments_skipped=3,
    pages_fetched=4,
    pages_skipped=9,
    failed=["PLTR"],
    no_annual_report=["XOM"],
)
DOWNLOAD = DownloadResult(
    selected=12,
    downloaded=11,
    bytes_downloaded=34_000_000,
    failed=["0000000001-24-000002"],
    remaining=0,
)


@pytest.fixture(autouse=True)
def environment(
    monkeypatch: pytest.MonkeyPatch, redis_url: str, tmp_path: Path
) -> Iterator[SyncRedis]:
    """Settings for the real Redis, and an empty Redis for each test."""
    for name in ("LOG_LEVEL", "UNIVERSE_FILE", "SEC_MAX_RPS", "RAW_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", redis_url)
    monkeypatch.setenv("SEC_USER_AGENT", USER_AGENT)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    client = SyncRedis.from_url(redis_url)
    client.flushdb()
    yield client
    client.close()
    get_settings.cache_clear()


@pytest.fixture
def redis(environment: SyncRedis) -> SyncRedis:
    return environment


def settings_for(redis_url: str) -> Settings:
    return Settings(_env_file=None, database_url=DATABASE_URL, redis_url=redis_url)


class Script:
    """A fake ingestion function: each call takes the next item and returns it or raises it."""

    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, settings: Settings, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        outcome = self.outcomes[0] if len(self.outcomes) == 1 else self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


# --------------------------------------------------------------------------------------
# The lock
# --------------------------------------------------------------------------------------


def test_the_first_taker_gets_the_lock_and_a_second_is_refused(
    redis_url: str, redis: SyncRedis
) -> None:
    settings = settings_for(redis_url)

    with task_lock(settings, "t", 60) as first, task_lock(settings, "t", 60) as second:
        assert (first, second) == (True, False)


def test_the_lock_is_released_when_the_block_ends(redis_url: str, redis: SyncRedis) -> None:
    settings = settings_for(redis_url)
    with task_lock(settings, "t", 60):
        assert redis.exists(LOCK_PREFIX + "t") == 1

    assert redis.exists(LOCK_PREFIX + "t") == 0
    with task_lock(settings, "t", 60) as again:
        assert again is True


def test_the_lock_is_released_when_the_block_raises(redis_url: str, redis: SyncRedis) -> None:
    settings = settings_for(redis_url)

    with pytest.raises(RuntimeError), task_lock(settings, "t", 60):
        raise RuntimeError("the task failed")

    assert redis.exists(LOCK_PREFIX + "t") == 0


def test_a_refused_run_does_not_release_the_holders_lock(redis_url: str, redis: SyncRedis) -> None:
    settings = settings_for(redis_url)

    with task_lock(settings, "t", 60):
        with task_lock(settings, "t", 60) as refused:
            assert refused is False
        assert redis.exists(LOCK_PREFIX + "t") == 1  # still the holder's


def test_the_lock_has_an_expiry_so_a_dead_holder_cannot_keep_it(
    redis_url: str, redis: SyncRedis
) -> None:
    with task_lock(settings_for(redis_url), "t", 90):
        ttl = redis.pttl(LOCK_PREFIX + "t")
        assert isinstance(ttl, int) and 0 < ttl <= 90_000  # the sync client returns an int


def test_an_expired_lock_can_be_taken(redis_url: str, redis: SyncRedis) -> None:
    redis.lock(LOCK_PREFIX + "t", timeout=1).acquire()  # a holder that dies without releasing
    time.sleep(1.3)

    with task_lock(settings_for(redis_url), "t", 60) as taken:
        assert taken is True


def test_only_the_owner_can_release_a_lock(redis_url: str, redis: SyncRedis) -> None:
    # The holder outlived its lock and someone else now holds it: the old one must not delete it.
    with capture_logs() as logs, task_lock(settings_for(redis_url), "t", 60):
        redis.set(LOCK_PREFIX + "t", "another-holder")

    assert redis.get(LOCK_PREFIX + "t") == b"another-holder"
    assert [e["name"] for e in logs if e["event"] == "task_lock_lost"] == ["t"]


def test_each_task_has_its_own_lock(redis_url: str, redis: SyncRedis) -> None:
    settings = settings_for(redis_url)

    with task_lock(settings, "a", 60) as first, task_lock(settings, "b", 60) as second:
        assert (first, second) == (True, True)


# --------------------------------------------------------------------------------------
# The tasks return their result as a plain dict
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("task", "name", "result"),
    [
        (tasks.sync_company_master_task, "sync_company_master", SYNC),
        (tasks.discover_filings_task, "discover_filings", DISCOVER),
        (tasks.download_filings_task, "download_filings", DOWNLOAD),
    ],
)
def test_a_task_returns_the_functions_result_as_a_dict(
    task: Any, name: str, result: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Script(result)
    monkeypatch.setattr(tasks, name, fake)

    outcome = task.apply()

    assert outcome.get() == dict(vars(result))
    assert len(fake.calls) == 1


def test_a_discover_with_failed_companies_is_still_a_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = Script(DISCOVER)  # failed=["PLTR"], no_annual_report=["XOM"]
    monkeypatch.setattr(tasks, "discover_filings", fake)

    outcome = tasks.discover_filings_task.apply()

    assert outcome.state == "SUCCESS"  # so the daily chain goes on to download
    assert outcome.get()["failed"] == ["PLTR"]
    assert outcome.get()["no_annual_report"] == ["XOM"]


def test_download_defaults_to_10k_and_10q_and_no_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Script(DOWNLOAD)
    monkeypatch.setattr(tasks, "download_filings", fake)

    tasks.download_filings_task.apply()

    assert fake.calls == [{"forms": DEFAULT_FORMS, "limit": None}]


def test_download_passes_the_trial_run_options_on(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Script(DOWNLOAD)
    monkeypatch.setattr(tasks, "download_filings", fake)

    tasks.download_filings_task.apply(kwargs={"forms": ["10-K", "8-K"], "limit": 5})

    assert fake.calls == [{"forms": ("10-K", "8-K"), "limit": 5}]


def test_bad_arguments_fail_the_task_without_a_retry() -> None:
    # The real download_filings checks its arguments before any I/O.
    outcome = tasks.download_filings_task.apply(kwargs={"forms": []})

    assert outcome.state == "FAILURE"
    with pytest.raises(ValueError, match="no forms"):
        outcome.get()


# --------------------------------------------------------------------------------------
# Errors: what is retried and what stops
# --------------------------------------------------------------------------------------


def test_a_block_fails_the_task_at_once_and_frees_the_lock(
    monkeypatch: pytest.MonkeyPatch, redis: SyncRedis
) -> None:
    fake = Script(EdgarBlocked("SEC refused the request", status_code=403))
    monkeypatch.setattr(tasks, "discover_filings", fake)

    outcome = tasks.discover_filings_task.apply()

    assert outcome.state == "FAILURE"
    with pytest.raises(EdgarBlocked):
        outcome.get()
    assert len(fake.calls) == 1  # never retried
    assert redis.exists(LOCK_PREFIX + TASK_DISCOVER_FILINGS) == 0


@pytest.mark.parametrize(
    "error",
    [
        EdgarUnavailable("the SEC is down"),
        ConnectionRefusedError("the database is not up yet"),
        OperationalError("select 1", {}, Exception("connection lost")),
    ],
    ids=["sec-unavailable", "connection-refused", "database-connection-lost"],
)
def test_a_transient_error_is_retried_until_it_works(
    error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The lock is released between attempts: otherwise the retry would find it held and be skipped.
    fake = Script(error, error, SYNC)
    monkeypatch.setattr(tasks, "sync_company_master", fake)

    outcome = tasks.sync_company_master_task.apply()

    assert outcome.get() == dict(vars(SYNC))
    assert len(fake.calls) == 3


def test_retries_stop_after_three_and_the_error_is_raised(
    monkeypatch: pytest.MonkeyPatch, redis: SyncRedis
) -> None:
    fake = Script(EdgarUnavailable("the SEC is down"))
    monkeypatch.setattr(tasks, "download_filings", fake)

    outcome = tasks.download_filings_task.apply()

    assert outcome.state == "FAILURE"
    with pytest.raises(EdgarUnavailable):
        outcome.get()
    assert len(fake.calls) == 4  # the first attempt and three retries
    assert redis.exists(LOCK_PREFIX + TASK_DOWNLOAD_FILINGS) == 0


# --------------------------------------------------------------------------------------
# Overlap
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("task", "name", "fn"),
    [
        (tasks.sync_company_master_task, TASK_SYNC_COMPANY_MASTER, "sync_company_master"),
        (tasks.discover_filings_task, TASK_DISCOVER_FILINGS, "discover_filings"),
        (tasks.download_filings_task, TASK_DOWNLOAD_FILINGS, "download_filings"),
    ],
)
def test_a_run_that_finds_its_lock_held_is_skipped_and_leaves_the_lock_alone(
    task: Callable[..., Any],
    name: str,
    fn: str,
    monkeypatch: pytest.MonkeyPatch,
    redis: SyncRedis,
) -> None:
    fake = Script(SYNC)
    monkeypatch.setattr(tasks, fn, fake)
    holder = redis.lock(LOCK_PREFIX + name, timeout=60)
    assert holder.acquire(blocking=False)

    with capture_logs() as logs:
        outcome = task.apply()  # type: ignore[attr-defined]

    assert outcome.get() == {"skipped": True, "reason": "already running"}
    assert fake.calls == []  # the function did not run
    assert redis.exists(LOCK_PREFIX + name) == 1  # and the holder still has its lock
    assert [e["log_level"] for e in logs if e["event"] == "task_skipped"] == ["warning"]


def test_a_task_runs_normally_once_the_lock_is_free_and_releases_it(
    monkeypatch: pytest.MonkeyPatch, redis: SyncRedis
) -> None:
    fake = Script(DISCOVER)
    monkeypatch.setattr(tasks, "discover_filings", fake)

    first = tasks.discover_filings_task.apply().get()
    second = tasks.discover_filings_task.apply().get()

    assert "skipped" not in first and "skipped" not in second
    assert len(fake.calls) == 2
    assert redis.exists(LOCK_PREFIX + TASK_DISCOVER_FILINGS) == 0


@pytest.fixture(autouse=True)
def no_job_recording(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests are about the wrappers; recording to job_runs has its own tests."""
    monkeypatch.setattr(tasks.Recorder, "_write", lambda self, action: None)
