"""What the app does when it is opened on its user's computer (spec launch.md 5).

A laptop is closed at any moment, so a worker first clears what an earlier run left unfinished.
"""

import asyncio
from collections.abc import Callable, Container

import structlog
from redis import Redis

from marketlens.core.config import Settings
from marketlens.core.queue import LOCK_PREFIX, queue_of
from marketlens.db.job_runs import close_interrupted
from marketlens.db.session import create_engine, create_session_factory

log = structlog.get_logger()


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
