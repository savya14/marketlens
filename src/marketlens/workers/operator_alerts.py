"""Alerts to the operator (spec launch.md 6): jobs that failed, companies whose XBRL concept
changed, and companies that stopped filing. Not the users' own alerts, which `alerts/` is for.

Each check finds everything that is wrong now, leaves out what was sent before, and sends the rest
as one message to `ALERT_WEBHOOK_URL`. What was sent is remembered in Redis, one key per alert, only
after the webhook accepted it. So a message can arrive twice (a crash in between, a lost Redis) but
none is lost: whatever could not be sent is found again by the next run.
"""

import json
import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.core.config import Settings
from marketlens.core.errors import MarketLensError
from marketlens.db.models import Company, Filing, JobRun
from marketlens.db.session import create_engine, create_session_factory

log = structlog.get_logger()

# How far back a job is still reported: longer than any outage of the scheduler we expect.
JOB_WINDOW = timedelta(days=7)
# A company files every quarter. Measured on the universe since 2019: 99% of the gaps between two
# filings are at most 122 days and the longest is 132, so a few companies pass this on time.
STALE_AFTER = timedelta(days=120)
# Said again every week while it lasts. An hour less, because the check runs at a fixed time and the
# key is written a moment after it.
REPEAT_STALE_AFTER = timedelta(days=7) - timedelta(hours=1)

KEY_PREFIX = "marketlens:alerted:"
# Discord refuses a message of more than 2,000 characters: 10 lines of 180 and a heading fit.
MAX_LINES = 10
MAX_LINE_CHARS = 180
SEND_TIMEOUT_SECONDS = 20


class AlertNotSent(MarketLensError):
    """The webhook did not accept a message. Never says which URL, because the URL is the secret."""


@dataclass(frozen=True)
class Alert:
    """One line of a message, and the key by which it is remembered once sent."""

    key: str
    line: str


# --------------------------------------------------------------------------------------
# Sending
# --------------------------------------------------------------------------------------


@contextmanager
def _without_request_log() -> Iterator[None]:
    """Keep httpx from logging the request: it logs every URL at INFO, and this one is a secret.

    A worker process runs one task at a time, so no other request loses its line.
    """
    logger = logging.getLogger("httpx")
    level = logger.level
    logger.setLevel(logging.WARNING)
    try:
        yield
    finally:
        logger.setLevel(level)


async def send_alert(settings: Settings, text: str) -> None:
    """Log the text and post it to the webhook; without a webhook the log is all there is."""
    log.warning("operator_alert", text=text)
    if settings.alert_webhook_url is None:
        return
    # An error message may quote text from outside, which must not be able to notify people.
    body = {"content": text, "allowed_mentions": {"parse": []}}
    problem = None
    try:
        with _without_request_log():
            async with httpx.AsyncClient(timeout=SEND_TIMEOUT_SECONDS) as client:
                url = settings.alert_webhook_url.get_secret_value()
                response = await client.post(url, json=body)
        if not response.is_success:
            problem = f"the webhook answered {response.status_code}"
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        problem = f"the webhook could not be reached ({type(exc).__name__})"
    if problem:  # raised out here, so that no traceback carries the original error along
        raise AlertNotSent(problem)


def one_line(text: str, limit: int = MAX_LINE_CHARS) -> str:
    """The text on one line, cut to `limit` characters."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def compose_message(heading: str, alerts: Sequence[Alert]) -> str:
    """The heading and one line per alert, at most `MAX_LINES`, then how many were left out."""
    lines = [
        f"MarketLens: {heading}",
        *(f"- {one_line(alert.line)}" for alert in alerts[:MAX_LINES]),
    ]
    if len(alerts) > MAX_LINES:
        lines.append(f"... and {len(alerts) - MAX_LINES} more")
    return "\n".join(lines)


async def send_new(
    settings: Settings, heading: str, alerts: Sequence[Alert], remember_for: timedelta
) -> int:
    """Send the alerts that were not sent within `remember_for`; how many that were.

    One message for all of them: when the SEC blocks us every company's job fails at once, and
    Discord refuses a burst of messages.
    """
    if not alerts:
        return 0
    redis = Redis.from_url(str(settings.redis_url))
    try:
        sent_before = await redis.mget([KEY_PREFIX + alert.key for alert in alerts])
        new = [alert for alert, sent in zip(alerts, sent_before, strict=True) if sent is None]
        if new:
            await send_alert(settings, compose_message(heading, new))
            async with redis.pipeline() as pipe:
                for alert in new:
                    pipe.set(KEY_PREFIX + alert.key, 1, ex=remember_for)
                await pipe.execute()
        return len(new)
    finally:
        await redis.aclose()


# --------------------------------------------------------------------------------------
# Finding
# --------------------------------------------------------------------------------------


async def job_alerts(session: AsyncSession, now: datetime) -> list[Alert]:
    """Jobs of the last week that failed, then facts jobs that changed a company's concept.

    Failures come first, so that a cut message never hides one behind a concept change.
    """
    recent = JobRun.finished_at >= now - JOB_WINDOW
    failed = await session.scalars(
        select(JobRun).where(JobRun.status == "failed", recent).order_by(JobRun.id)
    )
    alerts = [
        Alert(
            f"job:{job.id}",
            f"job {job.id} failed: {job.job_type} {json.dumps(job.params)}: {job.error}",
        )
        for job in failed
    ]
    changes = JobRun.stats[("warnings", "concept_choice_changed")].as_integer()
    changed = await session.execute(
        select(JobRun.id, JobRun.params["ticker"].as_string(), changes)
        .where(JobRun.status == "succeeded", recent, changes > 0)
        .order_by(JobRun.id)
    )
    alerts += [
        Alert(
            f"job:{job_id}",
            f"job {job_id}, {ticker}: another XBRL concept was chosen for {count} metric(s); "
            "look for concept_choice_changed in the log of worker-io",
        )
        for job_id, ticker, count in changed
    ]
    return alerts


async def stale_filer_alerts(session: AsyncSession, today: date) -> list[Alert]:
    """Universe companies without a 10-K or 10-Q in the last `STALE_AFTER`, A to Z.

    A company that reorganises files under a new CIK, and nothing else would tell us that the old
    one has gone quiet.
    """
    last = func.max(Filing.filing_date)
    rows = await session.execute(
        select(Company.ticker, last)
        .outerjoin(
            Filing,
            and_(Filing.company_id == Company.id, Filing.form_type.in_(("10-K", "10-Q"))),
        )
        .where(Company.in_universe.is_(True))
        .group_by(Company.ticker)
        .having(or_(last.is_(None), last < today - STALE_AFTER))
        .order_by(Company.ticker)
    )
    return [
        Alert(
            f"stale:{ticker}",
            f"{ticker}: no 10-K or 10-Q at all"
            if filed is None
            else f"{ticker}: last 10-K or 10-Q on {filed}, {(today - filed).days} days ago",
        )
        for ticker, filed in rows
    ]


# --------------------------------------------------------------------------------------
# The two checks
# --------------------------------------------------------------------------------------


async def alert_jobs(settings: Settings, now: datetime | None = None) -> int:
    """Report failed jobs and changed concepts, each once; how many were new."""
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            alerts = await job_alerts(session, now or datetime.now(UTC))
    finally:
        await engine.dispose()
    # Remembered a day longer than a job is looked at, so none is reported again at the end.
    return await send_new(settings, "background jobs", alerts, JOB_WINDOW + timedelta(days=1))


async def alert_stale_filers(settings: Settings, today: date | None = None) -> int:
    """Report companies that stopped filing, each once a week; how many were reported."""
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            alerts = await stale_filer_alerts(session, today or datetime.now(UTC).date())
    finally:
        await engine.dispose()
    heading = "companies that have not filed for a while (late, or a new CIK?)"
    return await send_new(settings, heading, alerts, REPEAT_STALE_AFTER)
