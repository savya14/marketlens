"""The admin endpoints (spec xbrl-facts.md 8.1): start ingestion, read the jobs.

Every route depends on `require_admin`. Jobs are rows of `job_runs`; the work runs in the Celery
workers, which the API reaches by publishing a task by name (`core.queue`).
"""

import hashlib
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis
from sqlalchemy import select

from marketlens.api.deps import (
    Publisher,
    SessionDep,
    SettingsDep,
    get_publisher,
    get_redis,
    require_admin,
)
from marketlens.api.problems import ProblemError, problem_responses
from marketlens.db.models import JobRun
from marketlens.db.models.job_run import JOB_STATUSES
from marketlens.ingestion.xbrl import (
    DEFAULT_START_YEAR,
    UnknownCompanyError,
    queue_company_facts,
)

router = APIRouter(
    prefix="/v1/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
    responses=problem_responses(
        {
            401: "No admin token, or the wrong one",
            422: "A value is missing, unknown or out of range",
            503: "No admin token is configured on this server",
        }
    ),
)

IDEMPOTENCY_TTL_SECONDS = 24 * 3600
IDEMPOTENCY_PREFIX = "marketlens:idem:"
MIN_START_YEAR = 2009
MAX_TICKERS = 50
JOBS_PAGE_MAX = 200
Stage = Literal["facts"]  # the other stages register themselves when they exist (spec 8.1)


def default_stages() -> list[Stage]:
    return ["facts"]


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tickers: list[str] | None = Field(
        default=None, max_length=MAX_TICKERS, description="Null or omitted: the whole universe"
    )
    start_year: int = Field(default=DEFAULT_START_YEAR, ge=MIN_START_YEAR, le=2100)
    stages: list[Stage] = Field(default_factory=default_stages, min_length=1)


class JobOut(BaseModel):
    job_id: int
    ticker: str
    stage: Stage
    status: str
    reused: bool


class IngestResponse(BaseModel):
    batch_id: str
    jobs: list[JobOut]


class JobRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_type: str
    params: dict[str, Any]
    status: str
    attempt: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    stats: dict[str, Any]
    celery_task_id: str | None


class JobsPage(BaseModel):
    jobs: list[JobRunOut]
    next_cursor: int | None


@router.post(
    "/ingest", status_code=202, response_model=IngestResponse, summary="Queue ingestion jobs"
)
async def ingest(
    body: IngestRequest,
    response: Response,
    settings: SettingsDep,
    redis: Annotated[Redis, Depends(get_redis)],
    publish: Annotated[Publisher, Depends(get_publisher)],
    idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
) -> IngestResponse:
    """Queue a facts job for each ticker (all of the universe if none are given).

    A repeated `Idempotency-Key` returns the first response and starts nothing. A ticker that
    already has a queued or running job gets that job back (`reused`).
    """
    redis_key = None
    if idempotency_key:
        redis_key = IDEMPOTENCY_PREFIX + hashlib.sha256(idempotency_key.encode()).hexdigest()
        stored = await redis.get(redis_key)
        if stored is not None:
            response.headers["Idempotent-Replay"] = "true"
            return IngestResponse.model_validate_json(stored)
    try:
        queued = await queue_company_facts(settings, body.tickers, body.start_year, publish=publish)
    except UnknownCompanyError as exc:
        raise ProblemError(422, "Unknown ticker", str(exc)) from exc
    result = IngestResponse(
        batch_id=uuid.uuid4().hex,
        jobs=[
            JobOut(
                job_id=j.job_id, ticker=j.ticker, stage="facts", status=j.status, reused=j.reused
            )
            for j in queued
        ],
    )
    if redis_key is not None:
        first = await redis.set(
            redis_key, result.model_dump_json(), nx=True, ex=IDEMPOTENCY_TTL_SECONDS
        )
        if not first:  # a concurrent request with the same key won; its answer is the answer
            stored = await redis.get(redis_key)
            if stored is not None:
                response.headers["Idempotent-Replay"] = "true"
                return IngestResponse.model_validate_json(stored)
    return result


@router.get("/jobs", response_model=JobsPage, summary="List jobs")
async def list_jobs(
    session: SessionDep,
    status: str | None = None,
    job_type: str | None = None,
    limit: Annotated[int, Query(ge=1, le=JOBS_PAGE_MAX)] = 50,
    cursor: Annotated[int | None, Query(ge=1)] = None,
) -> JobsPage:
    """Jobs, newest first; `next_cursor` is the id to pass as `cursor` for the next page."""
    if status is not None and status not in JOB_STATUSES:
        raise ProblemError(422, "Invalid request", f"status must be one of {list(JOB_STATUSES)}")
    query = select(JobRun).order_by(JobRun.id.desc()).limit(limit)
    if status is not None:
        query = query.where(JobRun.status == status)
    if job_type is not None:
        query = query.where(JobRun.job_type == job_type)
    if cursor is not None:
        query = query.where(JobRun.id < cursor)
    rows = list((await session.scalars(query)).all())
    return JobsPage(
        jobs=[JobRunOut.model_validate(r) for r in rows],
        next_cursor=rows[-1].id if len(rows) == limit else None,
    )


@router.get(
    "/jobs/{job_id}",
    response_model=JobRunOut,
    summary="One job",
    responses=problem_responses({404: "No job has this id"}),
)
async def get_job(job_id: int, session: SessionDep) -> JobRunOut:
    """One job of any type, with its parameters, outcome and counts."""
    job = await session.get(JobRun, job_id)
    if job is None:
        raise ProblemError(404, "Not found", f"no job {job_id}")
    return JobRunOut.model_validate(job)
