"""Recording background jobs in `job_runs` (spec xbrl-facts.md 3.3 and 8.3).

Small async functions over a session; the caller owns the transaction. A job is `queued` when the
API creates it, `running` when a worker starts it, then `succeeded`, `failed` or `skipped`.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import JobRun

ACTIVE = ("queued", "running")
INTERRUPTED = "Interrupted: the app was closed before this job ended"


def error_text(exc: BaseException) -> str:
    """`<ExceptionName>: <message>`, the form `filings.error` and `job_runs.error` use."""
    return f"{type(exc).__name__}: {exc}"


async def create_job(
    session: AsyncSession,
    job_type: str,
    params: dict[str, Any],
    *,
    celery_task_id: str | None = None,
    status: str = "queued",
) -> JobRun:
    """Insert a job and flush, so its id is known."""
    job = JobRun(job_type=job_type, params=params, status=status, celery_task_id=celery_task_id)
    session.add(job)
    await session.flush()
    return job


async def find_active_job(
    session: AsyncSession, job_type: str, params: dict[str, Any]
) -> JobRun | None:
    """A queued or running job of this type whose params contain `params` (the newest)."""
    return (
        await session.scalars(
            select(JobRun)
            .where(
                JobRun.job_type == job_type,
                JobRun.status.in_(ACTIVE),
                JobRun.params.contains(params),
            )
            .order_by(JobRun.id.desc())
            .limit(1)
        )
    ).one_or_none()


async def start_job(
    session: AsyncSession,
    job_type: str,
    params: dict[str, Any],
    *,
    celery_task_id: str | None,
    attempt: int,
    job_id: int | None = None,
) -> JobRun:
    """Mark a job `running` with its attempt number; create it if no row exists yet.

    A job made by the API is found by `job_id`. A scheduled task has no row: it is found by its
    Celery task id (a retry keeps the id, so a retry updates the same row) or created.
    """
    job: JobRun | None = None
    if job_id is not None:
        job = await session.get(JobRun, job_id)
    elif celery_task_id is not None:
        job = (
            await session.scalars(
                select(JobRun).where(
                    JobRun.job_type == job_type, JobRun.celery_task_id == celery_task_id
                )
            )
        ).one_or_none()
    if job is None:
        job = await create_job(session, job_type, params, celery_task_id=celery_task_id)
    job.status = "running"
    job.attempt = attempt
    job.error = None
    job.started_at = job.started_at or datetime.now(UTC)
    job.finished_at = (
        None  # set if the job was closed as interrupted and its message came after all
    )
    await session.flush()
    return job


async def finish_job(
    session: AsyncSession,
    job_id: int,
    *,
    status: str,
    stats: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    """Close a job: `succeeded`, `failed` (with `error`) or `skipped`."""
    job = await session.get(JobRun, job_id)
    if job is None:
        return
    job.status = status
    job.finished_at = datetime.now(UTC)
    job.error = error if status == "failed" else None
    if stats is not None:
        job.stats = stats
    await session.flush()


async def close_interrupted(session: AsyncSession, belongs: Callable[[str], bool]) -> int:
    """Close every queued or running job whose type `belongs` accepts as failed; return how many.

    Only for a moment when none of them can be running. A `queued` job is closed as well: its
    message may be gone (Redis loses its last changes in a power cut), and `find_active_job` would
    return that job for ever, so its company would never get another one.
    """
    active = (await session.scalars(select(JobRun).where(JobRun.status.in_(ACTIVE)))).all()
    closed = [job for job in active if belongs(job.job_type)]
    for job in closed:
        job.status = "failed"
        job.error = INTERRUPTED
        job.finished_at = datetime.now(UTC)
    await session.flush()
    return len(closed)
