"""What the app does when it is opened on its user's computer (spec launch.md 5).

A laptop is closed at any moment, so a worker first clears what an earlier run left unfinished.
Then, in a release, it asks whether the data is due for an update: when it starts, and every hour
after that, because a laptop can sleep for days with the app open.
"""

import asyncio
from collections.abc import Callable, Container
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from redis import Redis

from marketlens.core.config import Settings
from marketlens.core.queue import LOCK_PREFIX, queue_of
from marketlens.db.job_runs import close_interrupted
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.updates import DataUpdates, data_updates

log = structlog.get_logger()

CHECK_EVERY_SECONDS = 3600
# Less than a day: who opens the app at nine every morning gets an update every morning, although
# the last one ended a few minutes after nine.
UPDATE_EVERY = timedelta(hours=20)
# The figures of every company, as the Sunday run of the schedule. The refresh in between takes the
# companies with a filing in the last `RECENT_FILING_DAYS` (ingestion/xbrl.py). That is as long, so
# no filing falls between two full refreshes, however long the app was closed.
FULL_REFRESH_EVERY = timedelta(days=7)


@dataclass(frozen=True)
class NextUpdate:
    """Whether to start an update now, and with whose figures."""

    start: bool
    full: bool = False
    reason: str = ""  # why not


def decide(state: DataUpdates, now: datetime) -> NextUpdate:
    """The rule of spec launch.md 5.3.

    Jobs for one company's figures do not count as a running update: after the app was closed, those
    whose messages survived run first, and the update would wait an hour for the next check.
    """
    if state.step_running:
        return NextUpdate(start=False, reason="an update is running")
    if state.last_update is not None and now - state.last_update < UPDATE_EVERY:
        return NextUpdate(start=False, reason="the data is recent")
    full = state.last_full_refresh is None or now - state.last_full_refresh > FULL_REFRESH_EVERY
    return NextUpdate(start=True, full=full)


async def next_update(settings: Settings) -> NextUpdate:
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            now = datetime.now(UTC)
            return decide(await data_updates(session, now), now)
    finally:
        await engine.dispose()


def clear_interrupted(settings: Settings, queues: Container[str]) -> None:
    """Close the unfinished jobs of `queues` and remove their locks, before the worker takes work.

    Each queue has one worker (docker-compose.yml), so while that worker starts, nothing of its
    queue is running, whatever `job_runs` and the locks say. Left alone, a lock would skip the next
    run for up to its time limit, and a job would keep its company from getting a new one.

    A message that survived is still delivered and its job runs then, which every task allows.
    Best effort, like recording: a worker that cannot clear is no worse off than before.
    """

    def belongs(name: str) -> bool:
        return queue_of(name) in queues

    try:
        jobs = asyncio.run(_close_jobs(settings, belongs))
        locks = _remove_locks(settings, belongs)
    except Exception:
        log.warning("interrupted_jobs_not_cleared", exc_info=True)
        return
    if jobs or locks:
        log.info("interrupted_jobs_cleared", jobs=jobs, locks=locks)


async def _close_jobs(settings: Settings, belongs: Callable[[str], bool]) -> int:
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            closed = await close_interrupted(session, belongs)
            await session.commit()
            return closed
    finally:
        await engine.dispose()


def _remove_locks(settings: Settings, belongs: Callable[[str], bool]) -> int:
    client = Redis.from_url(str(settings.redis_url), decode_responses=True)
    try:
        held = list(client.scan_iter(LOCK_PREFIX + "*"))
        ours = [key for key in held if belongs(key.removeprefix(LOCK_PREFIX))]
        if ours:
            client.delete(*ours)
        return len(ours)
    finally:
        client.close()
