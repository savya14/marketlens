"""What a real `celery worker` process does with our structlog lines.

Celery redirects the worker's stdout into its own logger at WARNING by default, which relabelled
every line we printed as `WARNING/ForkPoolWorker-1` whatever its real level. Our lines are JSON
with their own `level` field, so they must reach the container's stdout untouched.
"""

import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from typing import Any

import pytest
from celery.result import AsyncResult

from marketlens.core.config import Settings
from marketlens.workers.celery_app import make_celery_app
from tests.helpers import ROOT

USER_AGENT = "MarketLens tests@marketlens.test"
DATABASE_URL = "postgresql+asyncpg://ml:secret@localhost:5432/marketlens"
WAIT = 40  # seconds for the worker to come up, and again for the task to finish


@pytest.fixture(scope="module")
def worker_output(
    redis_url: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[dict[str, Any]]:
    """Run a real worker, run the probe task once, and return what it wrote to stdout and stderr.

    One worker serves the whole module: the probe runs once and every test only reads the captured
    output, so none can change what another sees.
    """
    tmp_path = tmp_path_factory.mktemp("worker")
    url = redis_url.rsplit("/", 1)[0] + "/6"  # its own Redis database; nothing here is flushed
    env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(ROOT),  # so `-I tests.integration.worker_probe` can be imported
        "PYTHONUNBUFFERED": "1",
        "DATABASE_URL": DATABASE_URL,
        "REDIS_URL": url,
        "SEC_USER_AGENT": USER_AGENT,
    }
    # `-P solo`: on macOS billiard starts prefork children with `spawn`, where Celery cannot run
    # tasks at all, so a prefork worker is not testable there. The stdout redirect is the same in
    # every pool (in Docker, on Linux, it showed as `WARNING/ForkPoolWorker-1`).
    command = [
        sys.executable,
        "-m",
        "celery",
        "-A",
        "marketlens.workers.celery_app",
        "worker",
        "-Q",
        "io",
        "-P",
        "solo",
        "--loglevel",
        "INFO",
        "-I",
        "tests.integration.worker_probe",
    ]
    process = subprocess.Popen(
        command,
        cwd=tmp_path,  # an empty directory, so no .env is read
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    settings = Settings(_env_file=None, database_url=DATABASE_URL, redis_url=url)
    client = make_celery_app(settings, set_as_current=False)
    captured: dict[str, Any] = {}
    try:
        deadline = time.monotonic() + WAIT
        while not client.control.ping(timeout=1):  # up when a worker answers
            assert process.poll() is None, "the worker exited before it was ready"
            assert time.monotonic() < deadline, "the worker did not come up"
        result = AsyncResult(client.send_task("marketlens.test_probe").id, app=client)
        while not result.ready():
            assert time.monotonic() < deadline + WAIT, "the probe task did not finish"
            time.sleep(0.1)
        assert result.get() == "done"
    finally:
        process.terminate()  # a warm shutdown
        stdout, stderr = process.communicate(timeout=60)
        captured["stdout"], captured["stderr"] = stdout, stderr
    yield captured


def lines_with(output: dict[str, Any], text: str) -> list[str]:
    return [
        line for line in (output["stdout"] + "\n" + output["stderr"]).splitlines() if text in line
    ]


@pytest.mark.parametrize(
    ("event", "level"),
    [("probe_info", "info"), ("probe_warning", "warning"), ("probe_error", "error")],
)
def test_a_worker_log_line_keeps_its_own_level(
    worker_output: dict[str, Any], event: str, level: str
) -> None:
    (line,) = lines_with(worker_output, f'"{event}"')

    record = json.loads(line)  # the bare JSON line: nothing in front of it
    assert (record["event"], record["level"]) == (event, level)


def test_celery_does_not_relabel_our_lines_as_warnings(worker_output: dict[str, Any]) -> None:
    for line in lines_with(worker_output, '"probe_'):
        assert "WARNING/" not in line, line
        assert "PoolWorker" not in line, line
        assert not line.startswith("["), line  # Celery's own lines start with [date: LEVEL/...]


def test_our_lines_arrive_on_stdout_where_docker_logs_collects_them(
    worker_output: dict[str, Any],
) -> None:
    assert len([line for line in worker_output["stdout"].splitlines() if '"probe_' in line]) == 3


def test_celerys_own_log_lines_are_unchanged(worker_output: dict[str, Any]) -> None:
    # Only the redirect of our stdout is switched off, not Celery's logging.
    assert "ready." in worker_output["stderr"]
    assert "INFO/MainProcess" in worker_output["stderr"]
