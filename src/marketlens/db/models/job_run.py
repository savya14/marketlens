from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from marketlens.db.base import Base

JOB_STATUSES = ("queued", "running", "succeeded", "failed", "skipped")


class JobRun(Base):
    """One run of a background job, for the jobs endpoints (spec xbrl-facts.md 3.3 and 8)."""

    __tablename__ = "job_runs"
    __table_args__ = (
        CheckConstraint(
            "status in ('queued', 'running', 'succeeded', 'failed', 'skipped')", name="status_known"
        ),
        # The same rule as filings.error: a message belongs to a failure.
        CheckConstraint("error is null or status = 'failed'", name="error_only_when_failed"),
        Index("ix_job_runs_job_type_status_created_at", "job_type", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    job_type: Mapped[str] = mapped_column(String)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String, default="queued", server_default="queued")
    attempt: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)  # '<ExceptionName>: <message>', only if failed
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    celery_task_id: Mapped[str | None] = mapped_column(String)
