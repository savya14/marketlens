"""What the job history says about updates of the data (spec launch.md 5.3).

An update is a chain of tasks (`UPDATE_TASKS`); no row stands for all of it, so its state is read
from the rows of its steps. The workers use it to decide when the next one is due, the API to tell
the visitor how old the data is.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.core.queue import (
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
    UPDATE_TASKS,
)
from marketlens.db.job_runs import ACTIVE
from marketlens.db.models import JobRun

# An unfinished job older than this is not believed to be running. The longest time limit of a task
# is 4 hours; one that is killed at its limit stays `running` until its worker starts again.
ACTIVE_FOR = timedelta(hours=5)


@dataclass(frozen=True)
class DataUpdates:
    """The state of the updates at one moment."""

    last_update: datetime | None  # when the last complete update had its filings; None: never
    last_full_refresh: datetime | None  # when the figures of every company were last asked for
    step_running: bool  # discover, download, parse or the refresh is running now
    job_running: bool  # any job is waiting or running, one company's figures included
    failed: bool  # a step failed after the last complete update


async def data_updates(session: AsyncSession, now: datetime) -> DataUpdates:
    """Read the state of the updates from `job_runs`.

    An update is complete when its parsing and its refresh of the figures both succeeded. The steps
    before them need no look: the chain stops at a step that fails, so parsing never ran after it.
    Hence the older of the two is the time of the last complete update.
    """
    ended = func.max(JobRun.finished_at)
    succeeded = JobRun.status == "succeeded"
    refreshes = JobRun.job_type == TASK_REFRESH_COMPANY_FACTS
    active = (JobRun.status.in_(ACTIVE), JobRun.created_at > now - ACTIVE_FOR)
    steps = JobRun.job_type.in_(UPDATE_TASKS)
    parsed, refreshed, refreshed_fully, failed, active_steps, active_jobs = (
        await session.execute(
            select(
                ended.filter(succeeded, JobRun.job_type == TASK_PARSE_SECTIONS),
                ended.filter(succeeded, refreshes),
                ended.filter(succeeded, refreshes, JobRun.params.contains({"full": True})),
                ended.filter(JobRun.status == "failed", steps),
                func.count().filter(*active, steps),
                func.count().filter(*active),
            )
        )
    ).one()
    last_update = min(parsed, refreshed) if parsed and refreshed else None
    return DataUpdates(
        last_update=last_update,
        last_full_refresh=refreshed_fully,
        step_running=active_steps > 0,
        job_running=active_jobs > 0,
        failed=failed is not None and (last_update is None or failed > last_update),
    )
