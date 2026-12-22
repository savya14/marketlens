"""Alerts to the operator (spec launch.md 6): real Postgres and Redis, and a local web server that
plays Discord, so the request itself is tested too."""

import asyncio
import json
import logging
import threading
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis

from marketlens.core.config import Settings, get_settings
from marketlens.db.models import Company, Filing, JobRun
from marketlens.db.session import create_engine, create_session_factory
from marketlens.workers import tasks
from marketlens.workers.operator_alerts import (
    JOB_WINDOW,
    KEY_PREFIX,
    MAX_LINES,
    AlertNotSent,
    alert_jobs,
    alert_stale_filers,
    send_alert,
)

NOW = datetime(2026, 12, 22, 12, 20, tzinfo=UTC)
TODAY = NOW.date()
SECRET = "the-secret-part"


class Webhook:
    """What the fake Discord received, and what it answers."""

    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []
        self.status = 204
        self.url = ""

    @property
    def messages(self) -> list[str]:
        return [str(body["content"]) for body in self.bodies]


@pytest.fixture
def webhook() -> Iterator[Webhook]:
    hook = Webhook()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            hook.bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(hook.status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hook.url = f"http://127.0.0.1:{server.server_port}/api/webhooks/1/{SECRET}"
    yield hook
    server.shutdown()
    server.server_close()


@pytest.fixture
def settings(
    migrated_database_url: str, redis_url: str, redis_client: Redis, webhook: Webhook
) -> Settings:
    return Settings(
        _env_file=None,
        database_url=migrated_database_url,
        redis_url=redis_url,
        alert_webhook_url=webhook.url,
    )


async def save(settings: Settings, *rows: Any) -> None:
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            session.add_all(rows)
            await session.commit()
    finally:
        await engine.dispose()


def job(status: str, *, hours_ago: float = 1, **values: Any) -> JobRun:
    finished = None if status == "running" else NOW - timedelta(hours=hours_ago)
    values = {"job_type": "company_facts", "params": {"ticker": "KO"}, **values}
    return JobRun(status=status, finished_at=finished, **values)


def filing(company_id: int, number: int, form: str, filed: date) -> Filing:
    return Filing(
        company_id=company_id,
        accession_no=f"{company_id:010d}-26-{number:06d}",
        form_type=form,
        filing_date=filed,
        filed_at=datetime.combine(filed, datetime.min.time(), tzinfo=UTC),
        primary_doc_url="https://www.sec.gov/x.htm",
    )


# --------------------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------------------


async def test_a_failed_job_is_reported_once_with_its_type_params_and_error(
    settings: Settings, webhook: Webhook
) -> None:
    await save(
        settings,
        job("failed", error="UnlistedSplitError: KO split 2:1\n on 2026-12-01"),
        job("succeeded", stats={"metric_rows": 7, "warnings": {"odd_period": 3}}),
        job("skipped"),
        job("running"),
    )

    assert await alert_jobs(settings, NOW) == 1
    assert await alert_jobs(settings, NOW + timedelta(hours=1)) == 0

    assert webhook.messages == [
        "MarketLens: background jobs\n"
        '- job 1 failed: company_facts {"ticker": "KO"}: '
        "UnlistedSplitError: KO split 2:1 on 2026-12-01"
    ]
    # Text from outside may stand in an error; it must not be able to notify anybody.
    assert webhook.bodies[0]["allowed_mentions"] == {"parse": []}


async def test_a_job_that_fails_after_a_newer_one_is_still_reported(
    settings: Settings, webhook: Webhook
) -> None:
    """Jobs do not finish in the order of their ids, so remembering the last id would lose one."""
    slow, quick = job("running"), job("failed", error="E: quick")
    await save(settings, slow, quick)
    assert await alert_jobs(settings, NOW) == 1

    engine = create_engine(str(settings.database_url))
    async with create_session_factory(engine)() as session:
        row = await session.get(JobRun, 1)
        assert row is not None and row.status == "running"
        row.status, row.error, row.finished_at = "failed", "E: slow", NOW
        await session.commit()
    await engine.dispose()

    assert await alert_jobs(settings, NOW + timedelta(hours=1)) == 1
    assert "job 1 failed" in webhook.messages[1] and "job 2" not in webhook.messages[1]


async def test_a_changed_concept_is_reported_after_the_failures(
    settings: Settings, webhook: Webhook
) -> None:
    await save(
        settings,
        job("succeeded", stats={"warnings": {"concept_choice_changed": 2}}),
        job("succeeded", stats={"warnings": {"concept_choice_changed": 0}}),
        job("failed", error="E: later id, first line"),
    )

    assert await alert_jobs(settings, NOW) == 2

    _, first, second = webhook.messages[0].splitlines()
    assert first.startswith("- job 3 failed")
    assert second.startswith("- job 1, KO: another XBRL concept was chosen for 2 metric(s)")


async def test_old_failures_are_left_alone_and_what_was_sent_is_remembered_for_longer(
    settings: Settings, webhook: Webhook, redis_client: Redis
) -> None:
    week = JOB_WINDOW / timedelta(hours=1)
    await save(
        settings,
        job("failed", hours_ago=week + 1, error="E: old"),
        job("failed", hours_ago=week - 1, error="E: recent"),
    )

    assert await alert_jobs(settings, NOW) == 1

    assert "job 2 failed" in webhook.messages[0]
    assert await redis_client.ttl(f"{KEY_PREFIX}job:2") > JOB_WINDOW.total_seconds()


async def test_many_failures_are_one_message_that_discord_accepts(
    settings: Settings, webhook: Webhook
) -> None:
    await save(settings, *(job("failed", error="EdgarBlocked: " + "x" * 5000) for _ in range(50)))

    assert await alert_jobs(settings, NOW) == 50
    assert await alert_jobs(settings, NOW) == 0  # those that were only counted are not sent later

    (message,) = webhook.messages
    assert len(message) <= 2000
    assert len(message.splitlines()) == MAX_LINES + 2
    assert message.endswith("... and 40 more")


# --------------------------------------------------------------------------------------
# Companies that stopped filing
# --------------------------------------------------------------------------------------


async def test_only_companies_silent_for_more_than_120_days_are_reported(
    settings: Settings, webhook: Webhook
) -> None:
    await save(
        settings,
        *(
            Company(id=i, cik=f"{i:010d}", ticker=ticker, in_universe=ticker != "OUT")
            for i, ticker in enumerate(("LATE", "EDGE", "NONE", "OUT"), start=1)
        ),
    )
    ago = {days: TODAY - timedelta(days=days) for days in (1, 120, 121, 300)}
    await save(
        settings,
        filing(1, 1, "10-Q", ago[300]),
        filing(1, 2, "10-Q", ago[121]),
        filing(1, 3, "8-K", ago[1]),  # it still files, but not its reports
        filing(2, 1, "10-K", ago[120]),
        filing(4, 1, "10-K", ago[300]),
    )

    assert await alert_stale_filers(settings, TODAY) == 2

    assert webhook.messages[0].splitlines()[1:] == [
        "- LATE: last 10-K or 10-Q on 2026-08-23, 121 days ago",
        "- NONE: no 10-K or 10-Q at all",
    ]


async def test_a_silent_company_is_reported_again_the_same_time_next_week(
    settings: Settings, webhook: Webhook, redis_client: Redis
) -> None:
    await save(settings, Company(cik="0000000001", ticker="NONE", in_universe=True))

    assert await alert_stale_filers(settings, TODAY) == 1
    assert await alert_stale_filers(settings, TODAY + timedelta(days=1)) == 0

    six_days, week = 6 * 86400, 7 * 86400
    assert six_days < await redis_client.ttl(f"{KEY_PREFIX}stale:NONE") < week
    await redis_client.delete(f"{KEY_PREFIX}stale:NONE")  # what Redis does a week later
    assert await alert_stale_filers(settings, TODAY + timedelta(days=7)) == 1


# --------------------------------------------------------------------------------------
# Sending
# --------------------------------------------------------------------------------------


async def test_what_the_webhook_refuses_is_sent_by_the_next_run(
    settings: Settings, webhook: Webhook
) -> None:
    await save(settings, job("failed", error="E: x"))
    webhook.status = 429

    with pytest.raises(AlertNotSent, match="answered 429"):
        await alert_jobs(settings, NOW)
    webhook.status = 204

    assert await alert_jobs(settings, NOW) == 1
    assert webhook.messages[0] == webhook.messages[1]


async def test_the_webhooks_address_is_never_logged_or_raised(
    settings: Settings, webhook: Webhook, caplog: pytest.LogCaptureFixture, capsys: Any
) -> None:
    with caplog.at_level(logging.INFO, logger="httpx"):
        await send_alert(settings, "hello")
        assert SECRET not in caplog.text
        async with httpx.AsyncClient() as client:
            await client.post(webhook.url, json={"content": "without the guard"})
        assert SECRET in caplog.text  # so the check above can fail
        caplog.clear()

        nobody_there = SecretStr(f"http://127.0.0.1:9/{SECRET}")
        nobody = settings.model_copy(update={"alert_webhook_url": nobody_there})
        with pytest.raises(AlertNotSent, match="could not be reached") as caught:
            await send_alert(nobody, "hello")

    assert SECRET not in caplog.text + capsys.readouterr().out + str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert SECRET not in repr(settings)


async def test_without_a_webhook_an_alert_is_logged_once(
    settings: Settings, webhook: Webhook, capsys: Any
) -> None:
    await save(settings, job("failed", error="E: x"))
    logged_only = settings.model_copy(update={"alert_webhook_url": None})

    assert await alert_jobs(logged_only, NOW) == 1
    assert await alert_jobs(logged_only, NOW) == 0

    assert webhook.messages == []
    assert capsys.readouterr().out.count("job 1 failed") == 1


# --------------------------------------------------------------------------------------
# The tasks
# --------------------------------------------------------------------------------------


async def test_the_tasks_run_both_checks_and_leave_no_job_of_their_own(
    settings: Settings, webhook: Webhook, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    await save(
        settings,
        JobRun(job_type="t", status="failed", error="E: x", finished_at=datetime.now(UTC)),
        Company(cik="0000000001", ticker="NONE", in_universe=True),
    )
    monkeypatch.setenv("DATABASE_URL", str(settings.database_url))
    monkeypatch.setenv("REDIS_URL", str(settings.redis_url))
    monkeypatch.setenv("ALERT_WEBHOOK_URL", webhook.url)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    try:
        for task in (tasks.alert_jobs_task, tasks.alert_stale_filers_task):
            result = await asyncio.to_thread(task.apply)
            assert result.get() == {"alerted": 1}
    finally:
        get_settings.cache_clear()

    assert ["job 1 failed" in m or "NONE" in m for m in webhook.messages] == [True, True]
    assert await alert_jobs(settings, datetime.now(UTC)) == 0
    engine = create_engine(str(settings.database_url))
    async with create_session_factory(engine)() as session:
        assert await session.get(JobRun, 2) is None
    await engine.dispose()
