"""The tasks write `job_runs` (spec xbrl-facts.md 8.3): real Postgres and Redis, run in-process.

The ingestion functions are fakes; what is under test is the row each run leaves behind.
"""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from redis import Redis as SyncRedis
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from marketlens.core.config import get_settings
from marketlens.db.job_runs import create_job, find_active_job, finish_job, start_job
from marketlens.db.models import Company, Filing, JobRun
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.company_master import SyncResult
from marketlens.ingestion.edgar_client import EdgarBlocked, EdgarUnavailable
from marketlens.ingestion.xbrl import (
    JOB_COMPANY_FACTS,
    UnknownCompanyError,
    UnlistedSplitError,
    companies_with_recent_filings,
    queue_company_facts,
    refresh_company_facts,
)
from marketlens.workers import tasks
from marketlens.workers.tasks import LOCK_PREFIX

USER_AGENT = "MarketLens tests@marketlens.test"
SYNC = SyncResult(inserted=1, updated=2, unchanged=47, deactivated=0)


@pytest.fixture(autouse=True)
def environment(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str, redis_url: str, tmp_path: Path
) -> Iterator[SyncRedis]:
    for name in ("LOG_LEVEL", "UNIVERSE_FILE", "SEC_MAX_RPS", "RAW_DATA_DIR", "CONCEPT_MAP_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", migrated_database_url)
    monkeypatch.setenv("REDIS_URL", redis_url)
    monkeypatch.setenv("SEC_USER_AGENT", USER_AGENT)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    client = SyncRedis.from_url(redis_url)
    client.flushdb()
    yield client
    client.close()
    get_settings.cache_clear()


class Script:
    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[tuple[Any, ...]] = []

    async def __call__(self, *args: Any, **kwargs: Any) -> Any:
        self.calls.append((args[1:], kwargs))
        outcome = self.outcomes[0] if len(self.outcomes) == 1 else self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


@dataclass
class FakeFacts:
    ticker: str

    def as_stats(self) -> dict[str, Any]:
        return {"ticker": self.ticker, "metric_rows": 7}


async def select(url: str, sql: str) -> list[tuple[Any, ...]]:
    engine = create_engine(url)
    try:
        async with engine.connect() as connection:
            return [tuple(r) for r in await connection.execute(text(sql))]
    finally:
        await engine.dispose()


JOBS = (
    "select job_type, status, attempt, error, stats, celery_task_id is not null,"
    " started_at is not null, finished_at is not null from job_runs order by id"
)


# --------------------------------------------------------------------------------------
# W2's tasks
# --------------------------------------------------------------------------------------


async def test_a_successful_task_leaves_a_succeeded_row_with_its_result(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    monkeypatch.setattr(tasks, "sync_company_master", Script(SYNC))

    outcome = await _apply(tasks.sync_company_master_task)

    assert outcome.get() == dict(vars(SYNC))
    (job,) = await select(migrated_database_url, JOBS)
    assert job == (
        "marketlens.sync_company_master", "succeeded", 1, None, dict(vars(SYNC)), True, True, True,
    )  # fmt: skip


async def test_a_blocked_task_leaves_a_failed_row_with_the_error(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    monkeypatch.setattr(
        tasks, "discover_filings", Script(EdgarBlocked("SEC refused the request", status_code=403))
    )

    outcome = await _apply(tasks.discover_filings_task)

    assert outcome.state == "FAILURE"
    ((job_type, status, attempt, error, *_),) = await select(migrated_database_url, JOBS)
    assert (job_type, status, attempt) == ("marketlens.discover_filings", "failed", 1)
    assert error is not None and error.startswith("EdgarBlocked: ")


async def test_a_retried_task_keeps_one_row_whose_attempt_rises(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    error = EdgarUnavailable("the SEC is down")
    monkeypatch.setattr(tasks, "sync_company_master", Script(error, error, SYNC))

    await _apply(tasks.sync_company_master_task)

    ((_, status, attempt, error_text, *_),) = await select(migrated_database_url, JOBS)
    assert (status, attempt, error_text) == ("succeeded", 3, None)


async def test_a_task_that_exhausts_its_retries_ends_failed(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    monkeypatch.setattr(
        tasks, "download_filings", Script(OperationalError("select 1", {}, Exception("lost")))
    )

    outcome = await _apply(tasks.download_filings_task)

    assert outcome.state == "FAILURE"
    ((_, status, attempt, error_text, *_),) = await select(migrated_database_url, JOBS)
    assert (status, attempt) == ("failed", 4) and error_text is not None
    assert error_text.startswith("OperationalError")


async def test_a_skipped_run_is_recorded_as_skipped(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str, environment: SyncRedis
) -> None:
    fake = Script(SYNC)
    monkeypatch.setattr(tasks, "sync_company_master", fake)
    holder = environment.lock(LOCK_PREFIX + "marketlens.sync_company_master", timeout=60)
    assert holder.acquire(blocking=False)

    await _apply(tasks.sync_company_master_task)

    ((_, status, _, error_text, stats, *_),) = await select(migrated_database_url, JOBS)
    assert (status, error_text, stats) == ("skipped", None, {"reason": "already running"})
    assert fake.calls == []


async def test_the_daily_task_records_the_ids_of_its_chain(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    class Discover:
        id = "discover-id"
        parent = None

    class Download:
        id = "download-id"
        parent = Discover()

    class Last:
        id = "parse-id"
        parent = Download()

    class FakeChain:
        def __init__(self, *signatures: Any) -> None: ...

        def apply_async(self) -> Last:
            return Last()

    monkeypatch.setattr(tasks, "chain", FakeChain)

    outcome = await _apply(tasks.daily_filings_task)

    ids = {
        "discover_task_id": "discover-id",
        "download_task_id": "download-id",
        "parse_task_id": "parse-id",
    }
    assert outcome.get() == ids
    ((job_type, status, _, _, stats, *_),) = await select(migrated_database_url, JOBS)
    assert (job_type, status, stats) == ("marketlens.daily_filings", "succeeded", ids)


async def test_a_database_that_cannot_take_the_row_does_not_fail_the_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://nobody:nope@127.0.0.1:1/none")
    get_settings.cache_clear()
    monkeypatch.setattr(tasks, "sync_company_master", Script(SYNC))

    outcome = await _apply(tasks.sync_company_master_task)

    assert outcome.get() == dict(vars(SYNC))


# --------------------------------------------------------------------------------------
# The facts task
# --------------------------------------------------------------------------------------


async def make_job(url: str, ticker: str = "JPM", start_year: int = 2019) -> int:
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            job = await create_job(
                session, JOB_COMPANY_FACTS, {"ticker": ticker, "start_year": start_year},
                celery_task_id="abc",
            )  # fmt: skip
            await session.commit()
            return job.id
    finally:
        await engine.dispose()


async def test_the_facts_task_runs_its_job_and_records_the_stats(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    job_id = await make_job(migrated_database_url, "JPM", 2021)
    fake = Script(FakeFacts("JPM"))
    monkeypatch.setattr(tasks, "ingest_company_facts", fake)

    outcome = await _apply(tasks.ingest_company_facts_task, args=(job_id,))

    assert outcome.get() == {"ticker": "JPM", "metric_rows": 7}
    assert fake.calls == [(("JPM",), {"start_year": 2021})]
    ((job_type, status, attempt, _, stats, has_id, *_),) = await select(migrated_database_url, JOBS)
    assert (job_type, status, attempt, has_id) == ("company_facts", "succeeded", 1, True)
    assert stats == {"ticker": "JPM", "metric_rows": 7}


async def test_a_facts_task_whose_company_is_being_ingested_is_skipped(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str, environment: SyncRedis
) -> None:
    job_id = await make_job(migrated_database_url)
    fake = Script(FakeFacts("JPM"))
    monkeypatch.setattr(tasks, "ingest_company_facts", fake)
    holder = environment.lock(LOCK_PREFIX + "facts:JPM", timeout=60)
    assert holder.acquire(blocking=False)

    await _apply(tasks.ingest_company_facts_task, args=(job_id,))

    ((_, status, *_),) = await select(migrated_database_url, JOBS)
    assert status == "skipped" and fake.calls == []


async def test_a_facts_task_for_a_missing_job_fails_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "ingest_company_facts", Script(FakeFacts("JPM")))

    outcome = await _apply(tasks.ingest_company_facts_task, args=(999,))

    assert outcome.state == "FAILURE"


async def test_a_failed_facts_job_keeps_the_error(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    job_id = await make_job(migrated_database_url)
    monkeypatch.setattr(tasks, "ingest_company_facts", Script(UnknownCompanyError("no JPM")))

    await _apply(tasks.ingest_company_facts_task, args=(job_id,))

    ((_, status, _, error_text, *_),) = await select(migrated_database_url, JOBS)
    assert status == "failed" and error_text == "UnknownCompanyError: no JPM"


async def test_a_facts_job_that_finds_an_unlisted_split_fails_and_names_it(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    job_id = await make_job(migrated_database_url)
    message = (
        "JPM: split not in config/splits.yaml: 2x with the old basis last printed on 2024-05-29"
    )
    monkeypatch.setattr(tasks, "ingest_company_facts", Script(UnlistedSplitError(message)))

    await _apply(tasks.ingest_company_facts_task, args=(job_id,))

    ((_, status, _, error_text, *_),) = await select(migrated_database_url, JOBS)
    assert status == "failed" and error_text == f"UnlistedSplitError: {message}"


async def _apply(task: Any, args: tuple[Any, ...] = ()) -> Any:
    import asyncio

    return await asyncio.to_thread(task.apply, args)


# --------------------------------------------------------------------------------------
# job_runs functions
# --------------------------------------------------------------------------------------


async def test_start_job_finds_a_row_by_id_or_by_celery_task_id_or_creates_one(
    migrated_database_url: str,
) -> None:
    engine = create_engine(migrated_database_url)
    try:
        async with create_session_factory(engine)() as session:
            made = await create_job(session, "t", {"a": 1}, celery_task_id="id-1")
            by_id = await start_job(session, "t", {}, celery_task_id="x", attempt=1, job_id=made.id)
            by_task = await start_job(session, "t", {}, celery_task_id="id-1", attempt=2)
            created = await start_job(session, "t", {"b": 2}, celery_task_id="id-2", attempt=1)
            assert by_id.id == by_task.id == made.id and by_task.attempt == 2
            assert created.id != made.id and created.params == {"b": 2}
            await finish_job(session, made.id, status="failed", error="X: y")
            assert (made.status, made.error, made.finished_at is not None) == (
                "failed",
                "X: y",
                True,
            )
            await finish_job(session, made.id, status="succeeded", stats={"n": 1})
            assert (made.error, made.stats) == (None, {"n": 1})
            await finish_job(session, 999_999, status="failed", error="ignored")  # no such row
    finally:
        await engine.dispose()


async def test_find_active_job_matches_params_and_ignores_finished_jobs(
    migrated_database_url: str,
) -> None:
    engine = create_engine(migrated_database_url)
    try:
        async with create_session_factory(engine)() as session:
            done = await create_job(session, "t", {"ticker": "AAPL", "start_year": 2019})
            await finish_job(session, done.id, status="succeeded")
            live = await create_job(session, "t", {"ticker": "AAPL", "start_year": 2019})
            await create_job(session, "t", {"ticker": "MSFT"})
            found = await find_active_job(session, "t", {"ticker": "AAPL"})
            assert found is not None and found.id == live.id
            assert await find_active_job(session, "t", {"ticker": "NVDA"}) is None
            assert await find_active_job(session, "other", {"ticker": "AAPL"}) is None
    finally:
        await engine.dispose()


# --------------------------------------------------------------------------------------
# Queueing and the refresh
# --------------------------------------------------------------------------------------


class Published:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[Any], str]] = []

    def __call__(self, settings: Any, name: str, args: list[Any], task_id: str) -> None:
        self.calls.append((name, args, task_id))


async def seed_universe(url: str, recent: set[str]) -> None:
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            for i, ticker in enumerate(("AAPL", "MSFT", "NVDA")):
                company = Company(cik=f"{i + 1:010d}", ticker=ticker, in_universe=True)
                session.add(company)
                await session.flush()
                days_ago = 3 if ticker in recent else 40
                filed = datetime.now(UTC).date() - timedelta(days=days_ago)
                session.add(
                    Filing(
                        company_id=company.id, accession_no=f"{i + 1:010d}-26-000001",
                        form_type="10-Q", filing_date=filed,
                        filed_at=datetime.combine(filed, datetime.min.time(), tzinfo=UTC),
                        period_of_report=filed, primary_doc_url="https://www.sec.gov/x.htm",
                    )
                )  # fmt: skip
            session.add(Company(cik="0000000099", ticker="OUT", in_universe=False))
            await session.commit()
    finally:
        await engine.dispose()


async def test_one_job_per_ticker_is_committed_then_published(
    migrated_database_url: str,
) -> None:
    await seed_universe(migrated_database_url, set())
    published = Published()

    jobs = await queue_company_facts(
        get_settings(), ["MSFT", "AAPL", "AAPL"], 2020, publish=published
    )

    assert [(j.ticker, j.status, j.reused) for j in jobs] == [
        ("MSFT", "queued", False), ("AAPL", "queued", False),
    ]  # fmt: skip
    rows = await select(
        migrated_database_url, "select params, celery_task_id from job_runs order by id"
    )
    assert [r[0] for r in rows] == [
        {"ticker": "MSFT", "start_year": 2020}, {"ticker": "AAPL", "start_year": 2020},
    ]  # fmt: skip
    assert [(c[0], c[1]) for c in published.calls] == [
        ("marketlens.ingest_company_facts", [jobs[0].job_id]),
        ("marketlens.ingest_company_facts", [jobs[1].job_id]),
    ]
    assert [c[2] for c in published.calls] == [r[1] for r in rows]


async def test_no_tickers_means_the_whole_universe_and_not_companies_outside_it(
    migrated_database_url: str,
) -> None:
    await seed_universe(migrated_database_url, set())

    jobs = await queue_company_facts(get_settings(), None, 2019, publish=Published())

    assert [j.ticker for j in jobs] == ["AAPL", "MSFT", "NVDA"]


async def test_a_ticker_with_a_live_job_gets_that_job_back_and_is_not_published_again(
    migrated_database_url: str,
) -> None:
    await seed_universe(migrated_database_url, set())
    first = Published()
    before = await queue_company_facts(get_settings(), ["AAPL"], 2019, publish=first)
    second = Published()

    again = await queue_company_facts(get_settings(), ["AAPL", "MSFT"], 2019, publish=second)

    assert again[0].reused and again[0].job_id == before[0].job_id and not again[1].reused
    assert [c[1] for c in second.calls] == [[again[1].job_id]]


async def test_an_unknown_or_out_of_universe_ticker_queues_nothing(
    migrated_database_url: str,
) -> None:
    await seed_universe(migrated_database_url, set())
    published = Published()

    with pytest.raises(UnknownCompanyError, match="OUT"):
        await queue_company_facts(get_settings(), ["AAPL", "OUT", "ZZZ"], 2019, publish=published)

    assert published.calls == []
    assert await select(migrated_database_url, "select count(*) from job_runs") == [(0,)]


async def test_the_daily_refresh_takes_companies_with_a_filing_this_week(
    migrated_database_url: str,
) -> None:
    await seed_universe(migrated_database_url, {"MSFT"})
    published = Published()

    result = await refresh_company_facts(get_settings(), publish=published)

    assert (result.tickers, result.queued, result.reused) == (["MSFT"], 1, 0)
    assert len(published.calls) == 1


async def test_the_weekly_refresh_takes_every_company(migrated_database_url: str) -> None:
    await seed_universe(migrated_database_url, {"MSFT"})
    published = Published()

    result = await refresh_company_facts(get_settings(), full=True, publish=published)

    assert result.tickers == ["AAPL", "MSFT", "NVDA"] and result.queued == 3


async def test_a_quiet_week_queues_nothing(migrated_database_url: str) -> None:
    await seed_universe(migrated_database_url, set())
    published = Published()

    result = await refresh_company_facts(get_settings(), publish=published)

    assert (result.tickers, result.queued) == ([], 0) and published.calls == []


async def test_the_recent_window_is_seven_days(migrated_database_url: str) -> None:
    await seed_universe(migrated_database_url, {"NVDA"})
    engine = create_engine(migrated_database_url)
    try:
        async with create_session_factory(engine)() as session:
            today = datetime.now(UTC).date()
            assert await companies_with_recent_filings(session, today) == ["NVDA"]
            assert await companies_with_recent_filings(session, today + timedelta(days=4)) == [
                "NVDA"
            ]
            assert await companies_with_recent_filings(session, today + timedelta(days=5)) == []
    finally:
        await engine.dispose()


def test_job_payloads_are_plain_json() -> None:
    assert json.loads(json.dumps(FakeFacts("JPM").as_stats()))["metric_rows"] == 7


_ = (Callable, date, JobRun)  # imported for the signatures above


async def test_the_refresh_task_passes_full_on_and_records_its_result(
    monkeypatch: pytest.MonkeyPatch, migrated_database_url: str
) -> None:
    from marketlens.ingestion.xbrl import RefreshResult

    fake = Script(RefreshResult(["AAPL"], 1, 0))
    monkeypatch.setattr(tasks, "refresh_company_facts", fake)

    outcome = await _apply(tasks.refresh_company_facts_task, args=(True,))

    assert outcome.get() == {"tickers": ["AAPL"], "queued": 1, "reused": 0}
    assert fake.calls == [((), {"full": True})]
    ((job_type, status, *_),) = await select(migrated_database_url, JOBS)
    assert (job_type, status) == ("marketlens.refresh_company_facts", "succeeded")
