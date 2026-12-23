"""The Celery app, its schedule and the worker's startup check. No broker, database or network.

The module-level `app` is only used for settings that do not depend on the environment (routes,
schedule, semantics). Anything about the broker is checked on a freshly built app, so the result
does not depend on which test configured the shared one first.
"""

import os
import re
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from celery.schedules import crontab

from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import TASK_DISCOVER_FILINGS, TASK_DOWNLOAD_FILINGS
from marketlens.ingestion.edgar_client import (
    EdgarBlocked,
    EdgarConfigError,
    EdgarUnavailable,
)
from marketlens.ingestion.filings import NoCompaniesError
from marketlens.workers import tasks
from marketlens.workers.celery_app import (
    BEAT_SCHEDULE,
    CPU_QUEUE,
    IO_QUEUE,
    TASK_ALERT_JOBS,
    TASK_ALERT_STALE_FILERS,
    TASK_DAILY_FILINGS,
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
    TASK_SYNC_COMPANY_MASTER,
    TASK_UPDATE_IF_DUE,
    WorkerConfigError,
    app,
    check_worker_settings,
    make_celery_app,
)
from tests.helpers import ROOT

DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
REDIS_URL = "redis://:secret@localhost:6379/0"
USER_AGENT = "MarketLens tests@marketlens.test"
IO_TASKS = (
    TASK_SYNC_COMPANY_MASTER,
    TASK_DISCOVER_FILINGS,
    TASK_DOWNLOAD_FILINGS,
    TASK_REFRESH_COMPANY_FACTS,
    TASK_DAILY_FILINGS,
    TASK_ALERT_JOBS,
    TASK_ALERT_STALE_FILERS,
    TASK_UPDATE_IF_DUE,
)


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for name in ("LOG_LEVEL", "UNIVERSE_FILE", "SEC_USER_AGENT", "SEC_MAX_RPS", "RAW_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)
    monkeypatch.chdir(tmp_path)  # Settings reads ./.env; an empty directory keeps tests hermetic
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def settings_with(**overrides: Any) -> Settings:
    values: dict[str, Any] = {"database_url": DATABASE_URL, "redis_url": REDIS_URL}
    values.update(overrides)
    return Settings(_env_file=None, **values)


# --------------------------------------------------------------------------------------
# The startup check
# --------------------------------------------------------------------------------------


def test_the_check_refuses_a_missing_user_agent_and_says_where_to_set_it() -> None:
    with pytest.raises(WorkerConfigError) as raised:
        check_worker_settings(settings_with())

    assert "SEC_USER_AGENT" in str(raised.value)
    assert ".env" in str(raised.value)


def test_the_check_accepts_a_user_agent() -> None:
    check_worker_settings(settings_with(sec_user_agent=USER_AGENT))


def run_celery(*args: str, env: dict[str, str], cwd: Path) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", "celery", "-A", "marketlens.workers.celery_app", *args],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def process_env(**extra: str) -> dict[str, str]:
    return {
        "PATH": os.environ["PATH"],
        "DATABASE_URL": DATABASE_URL,
        "REDIS_URL": "redis://:secret@localhost:6399/0",  # nothing listens here
        **extra,
    }


@pytest.mark.parametrize("given", [{}, {"SEC_USER_AGENT": ""}], ids=["missing", "empty"])
def test_a_real_worker_refuses_to_start_without_a_user_agent(
    tmp_path: Path, given: dict[str, str]
) -> None:
    # A bootstep, not a signal handler: Celery swallows exceptions raised by signal handlers.
    # Empty is what Compose passes when .env has none.
    process = run_celery("worker", "-Q", "io", "-c", "1", env=process_env(**given), cwd=tmp_path)

    _, stderr = process.communicate(timeout=30)

    assert process.returncode == 1
    assert "WorkerConfigError: SEC_USER_AGENT must be set" in stderr


def test_the_cpu_worker_starts_without_a_user_agent(tmp_path: Path) -> None:
    # It only parses files that are already on disk and never calls the SEC.
    process = run_celery("worker", "-Q", "cpu", "-c", "1", env=process_env(), cwd=tmp_path)

    assert stays_running(process, 4)


def test_a_worker_that_takes_both_queues_still_needs_the_user_agent(tmp_path: Path) -> None:
    process = run_celery("worker", "-Q", "cpu,io", "-c", "1", env=process_env(), cwd=tmp_path)

    _, stderr = process.communicate(timeout=30)

    assert process.returncode == 1 and "SEC_USER_AGENT must be set" in stderr


def stays_running(process: subprocess.Popen[str], seconds: float) -> bool:
    """Whether the process is still up after `seconds`; it is stopped either way."""
    time.sleep(seconds)
    running = process.poll() is None
    process.terminate()
    process.communicate(timeout=30)
    return running


def test_a_real_worker_with_a_user_agent_starts(tmp_path: Path) -> None:
    # The broker is unreachable, so the worker only retries; the point is that it did not refuse.
    env = process_env(SEC_USER_AGENT=USER_AGENT)

    process = run_celery("worker", "-Q", "io", "-c", "1", env=env, cwd=tmp_path)

    assert stays_running(process, 4)


def test_beat_starts_without_a_user_agent(tmp_path: Path) -> None:
    # Beat never calls the SEC, so the check is for workers only.
    args = ("beat", "--schedule", str(tmp_path / "schedule"))

    process = run_celery(*args, env=process_env(), cwd=tmp_path)

    assert stays_running(process, 4)


def test_importing_the_workers_needs_no_environment(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-c", "import marketlens.workers.celery_app, marketlens.workers.tasks"],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert done.returncode == 0, done.stderr


# --------------------------------------------------------------------------------------
# The app
# --------------------------------------------------------------------------------------


def test_every_task_is_registered_and_routed_to_a_queue_a_worker_reads() -> None:
    queues = {name: IO_QUEUE for name in IO_TASKS} | {TASK_PARSE_SECTIONS: CPU_QUEUE}

    for name, queue in queues.items():
        assert name in app.tasks
        assert app.amqp.router.route({}, name)["queue"].name == queue


def test_a_task_that_is_not_ours_is_not_routed_to_io() -> None:
    assert app.amqp.router.route({}, "someone.else")["queue"].name != IO_QUEUE


def test_tasks_follow_the_trd_semantics() -> None:
    conf = app.conf

    assert conf.task_acks_late is True  # a crashed worker's task is redelivered (TRD section 4)
    assert conf.worker_prefetch_multiplier == 1  # tasks are long: one at a time per slot
    assert conf.task_serializer == conf.result_serializer == "json"
    assert list(conf.accept_content) == ["json"]
    assert conf.timezone == "UTC"
    assert conf.enable_utc is True
    assert conf.result_expires == 24 * 3600
    assert conf.worker_redirect_stdouts is False  # our JSON lines keep their own level


def test_an_app_without_settings_takes_the_broker_from_the_environment() -> None:
    fresh = make_celery_app(set_as_current=False)

    assert fresh.conf.broker_url == REDIS_URL
    assert fresh.conf.result_backend == REDIS_URL


def test_an_app_built_with_settings_uses_them_and_not_the_environment() -> None:
    other = "redis://:other@redis.example:6380/3"

    fresh = make_celery_app(settings_with(redis_url=other), set_as_current=False)

    assert fresh.conf.broker_url == other
    assert fresh.conf.result_backend == other


# --------------------------------------------------------------------------------------
# The schedule
# --------------------------------------------------------------------------------------


def test_the_company_sync_runs_on_sundays_at_0200_utc() -> None:
    entry = BEAT_SCHEDULE["sync-company-master"]

    assert entry["task"] == TASK_SYNC_COMPANY_MASTER
    assert entry["schedule"] == crontab(minute=0, hour=2, day_of_week="sunday")
    assert (entry["schedule"].minute, entry["schedule"].hour) == ({0}, {2})
    assert entry["schedule"].day_of_week == {0}  # Celery counts Sunday as 0


def test_discover_download_and_parse_run_daily_at_0300_utc_as_one_chain() -> None:
    entry = BEAT_SCHEDULE["daily-filings"]

    assert entry["task"] == TASK_DAILY_FILINGS  # the orchestrator, not discover on its own
    assert entry["schedule"] == crontab(minute=0, hour=3)
    assert entry["schedule"].day_of_week == set(range(7))


def test_the_schedule_has_exactly_these_tasks_and_nothing_scheduled_alone() -> None:
    scheduled = {entry["task"] for entry in BEAT_SCHEDULE.values()}

    assert scheduled == {
        TASK_SYNC_COMPANY_MASTER,
        TASK_DAILY_FILINGS,
        TASK_REFRESH_COMPANY_FACTS,
        TASK_ALERT_JOBS,
        TASK_ALERT_STALE_FILERS,
    }
    assert len(BEAT_SCHEDULE) == 6
    # Download and parse never run on their own timer: only behind a discover, through the chain.
    assert TASK_DOWNLOAD_FILINGS not in scheduled
    assert TASK_PARSE_SECTIONS not in scheduled
    assert TASK_DISCOVER_FILINGS not in scheduled


def test_facts_are_refreshed_daily_at_0400_for_recent_filings_and_on_sundays_at_0430_for_all() -> (
    None
):
    daily = BEAT_SCHEDULE["refresh-company-facts"]
    weekly = BEAT_SCHEDULE["refresh-company-facts-weekly"]

    assert daily["schedule"] == crontab(minute=0, hour=4) and "kwargs" not in daily
    assert weekly["schedule"] == crontab(minute=30, hour=4, day_of_week="sunday")
    assert weekly["kwargs"] == {"full": True}
    # After the 03:00 chain that downloads the day's filings.
    assert daily["schedule"].hour == {4} and BEAT_SCHEDULE["daily-filings"]["schedule"].hour == {3}


def test_jobs_are_checked_every_hour_and_silent_companies_after_the_mornings_chain() -> None:
    jobs, filers = BEAT_SCHEDULE["alert-jobs"], BEAT_SCHEDULE["alert-stale-filers"]

    assert jobs["task"] == TASK_ALERT_JOBS and jobs["schedule"] == crontab(minute=20)
    assert jobs["options"]["expires"] <= 3600  # never a backlog: the next run finds the same jobs
    assert filers["task"] == TASK_ALERT_STALE_FILERS
    assert filers["schedule"] == crontab(minute=30, hour=6)


def test_scheduled_tasks_exist_and_expire_if_no_worker_takes_them() -> None:
    for entry in BEAT_SCHEDULE.values():
        assert entry["task"] in app.tasks
        assert 0 < entry["options"]["expires"] <= 24 * 3600


def test_the_app_carries_the_schedule() -> None:
    assert app.conf.beat_schedule == BEAT_SCHEDULE


# --------------------------------------------------------------------------------------
# Time limits and retries
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("task", "hard"),
    [
        (tasks.sync_company_master_task, tasks.SYNC_TIME_LIMIT),
        (tasks.discover_filings_task, tasks.DISCOVER_TIME_LIMIT),
        (tasks.download_filings_task, tasks.DOWNLOAD_TIME_LIMIT),
        (tasks.parse_sections_task, tasks.PARSE_TIME_LIMIT),
        (tasks.alert_jobs_task, tasks.ALERT_TIME_LIMIT),
        (tasks.alert_stale_filers_task, tasks.ALERT_TIME_LIMIT),
        (tasks.update_if_due_task, tasks.CHECK_TIME_LIMIT),
    ],
)
def test_each_task_has_a_hard_limit_and_an_earlier_soft_limit(task: Any, hard: int) -> None:
    assert task.time_limit == hard
    assert task.soft_time_limit == hard - tasks.SOFT_LIMIT_MARGIN


def test_transient_errors_are_retried_and_a_block_never_is() -> None:
    assert issubclass(EdgarUnavailable, tasks.TRANSIENT_ERRORS)
    assert issubclass(ConnectionRefusedError, tasks.TRANSIENT_ERRORS)
    for never in (EdgarBlocked, EdgarConfigError, NoCompaniesError, ValueError):
        assert not issubclass(never, tasks.TRANSIENT_ERRORS), never


@pytest.mark.parametrize(
    "task",
    [
        tasks.sync_company_master_task,
        tasks.discover_filings_task,
        tasks.download_filings_task,
        tasks.parse_sections_task,
    ],
)
def test_retries_back_off_and_are_capped(task: Any) -> None:
    assert task.max_retries == 3
    assert task.retry_backoff == 60
    assert task.retry_backoff_max == 900
    assert task.retry_jitter is True


# --------------------------------------------------------------------------------------
# Compose, the Makefile and the image
# --------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    loaded = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    services: dict[str, Any] = loaded["services"]
    return services


def recipe(target: str) -> list[str]:
    """The command lines of a Makefile target."""
    lines = (ROOT / "Makefile").read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if re.match(rf"{re.escape(target)}:", line))
    found = []
    for line in lines[start + 1 :]:
        if line.startswith("\t"):
            found.append(line.strip())
        elif line.strip() and not line.startswith("#"):
            break
    return found


def test_the_scheduler_is_behind_a_compose_profile(compose: dict[str, Any]) -> None:
    assert compose["beat"]["profiles"] == ["scheduler"]
    assert "profiles" not in compose["worker-io"]  # the worker starts with the rest


def test_there_is_exactly_one_beat_service_and_it_is_not_scaled(compose: dict[str, Any]) -> None:
    assert [name for name in compose if "beat" in name] == ["beat"]
    assert "deploy" not in compose["beat"]
    assert "scale" not in compose["beat"]


def test_make_up_does_not_start_the_scheduler() -> None:
    commands = " ".join(recipe("up"))

    assert "docker compose up" in commands
    assert "scheduler" not in commands
    assert "beat" not in commands


def test_scheduler_up_and_down_name_the_profile_and_beat() -> None:
    up = " ".join(recipe("scheduler-up"))
    down = " ".join(recipe("scheduler-down"))

    assert "--profile scheduler" in up and "up" in up and "beat" in up
    assert "--profile scheduler" in down and "stop beat" in down and "rm" in down


def test_make_down_also_stops_a_running_scheduler() -> None:
    assert "--profile scheduler" in " ".join(recipe("down"))


def test_run_task_calls_the_task_through_the_worker() -> None:
    commands = " ".join(recipe("run-task"))

    assert "docker compose exec worker-io celery -A marketlens.workers.celery_app call" in commands
    assert "marketlens.$(TASK)" in commands


def test_the_worker_runs_the_io_queue_with_four_slots(compose: dict[str, Any]) -> None:
    command = compose["worker-io"]["command"]

    assert command[:4] == ["celery", "-A", "marketlens.workers.celery_app", "worker"]
    assert command[command.index("-Q") + 1] == "io"
    assert command[command.index("-c") + 1] == "4"


def test_the_worker_gets_the_user_agent_from_env_and_compose_starts_without_it(
    compose: dict[str, Any],
) -> None:
    environment = compose["worker-io"]["environment"]

    assert environment["SEC_USER_AGENT"] == "${SEC_USER_AGENT:-}"
    assert environment["SEC_MAX_RPS"] == "${SEC_MAX_RPS:-8}"
    assert environment["RAW_DATA_DIR"] == "/data/raw"
    assert "@postgres:5432/" in environment["DATABASE_URL"]
    assert "@redis:6379/" in environment["REDIS_URL"]


def test_documents_are_bind_mounted_from_the_host_store(compose: dict[str, Any]) -> None:
    assert "./data/raw:/data/raw" in compose["worker-io"]["volumes"]


def test_the_worker_waits_for_healthy_services_and_has_a_health_check(
    compose: dict[str, Any],
) -> None:
    worker = compose["worker-io"]

    assert worker["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert worker["depends_on"]["redis"]["condition"] == "service_healthy"
    assert "inspect ping" in worker["healthcheck"]["test"][1]


def test_the_cpu_worker_reads_the_same_documents_and_gets_no_user_agent(
    compose: dict[str, Any],
) -> None:
    cpu, io = compose["worker-cpu"], compose["worker-io"]
    command = cpu["command"]

    assert command[command.index("-Q") + 1] == "cpu"
    assert command[command.index("-c") + 1] == "${WORKER_CPU_CONCURRENCY:-2}"
    assert cpu["volumes"] == io["volumes"] and cpu["healthcheck"] == io["healthcheck"]
    # Nor the alert webhook: the tasks that send alerts run on the `io` queue.
    only_io = {"SEC_USER_AGENT", "SEC_MAX_RPS", "ALERT_WEBHOOK_URL"}
    assert cpu["environment"] == {k: v for k, v in io["environment"].items() if k not in only_io}


def test_only_the_io_worker_gets_the_alert_webhook_and_starts_without_one(
    compose: dict[str, Any],
) -> None:
    given = {name: s.get("environment", {}).get("ALERT_WEBHOOK_URL") for name, s in compose.items()}

    assert {name: value for name, value in given.items() if value is not None} == {
        "worker-io": "${ALERT_WEBHOOK_URL:-}"
    }


def test_beat_needs_the_broker_and_settings_but_not_the_sec(compose: dict[str, Any]) -> None:
    environment = compose["beat"]["environment"]

    assert {"DATABASE_URL", "REDIS_URL"} <= set(environment)
    assert "SEC_USER_AGENT" not in environment
    assert compose["beat"]["command"][:4] == [
        "celery",
        "-A",
        "marketlens.workers.celery_app",
        "beat",
    ]


def test_the_image_ships_the_universe_file_the_sync_reads() -> None:
    assert "!config" in (ROOT / ".dockerignore").read_text().splitlines()
    assert "COPY config /app/config" in (ROOT / "Dockerfile").read_text()
