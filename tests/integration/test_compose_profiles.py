"""What Docker Compose itself makes of docker-compose.yml, using `docker compose config`.

This starts nothing: it only reads the file. An empty env file is passed, so a developer's real
.env does not leak into the result.
"""

import os
import subprocess
from pathlib import Path

from tests.helpers import ROOT

REQUIRED = {
    "POSTGRES_USER": "u",
    "POSTGRES_PASSWORD": "p",
    "POSTGRES_DB": "d",
    "REDIS_PASSWORD": "r",
    "SEC_USER_AGENT": "MarketLens tests@marketlens.test",
}


def compose(
    tmp_path: Path, *args: str, **overrides: str | None
) -> subprocess.CompletedProcess[str]:
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("")
    env = {k: v for k, v in os.environ.items() if k not in REQUIRED and k != "SEC_MAX_RPS"}
    env.update(REQUIRED)
    for name, value in overrides.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run(
        ["docker", "compose", "--env-file", str(empty_env), *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def services(tmp_path: Path, *flags: str) -> set[str]:
    done = compose(tmp_path, *flags, "config", "--services")
    assert done.returncode == 0, done.stderr
    return set(done.stdout.split())


def test_make_up_starts_the_workers_but_not_the_scheduler(tmp_path: Path) -> None:
    assert services(tmp_path) == {"postgres", "redis", "api", "worker-io", "worker-cpu"}


def test_the_scheduler_profile_adds_beat(tmp_path: Path) -> None:
    assert services(tmp_path, "--profile", "scheduler") == {
        "postgres",
        "redis",
        "api",
        "worker-io",
        "worker-cpu",
        "beat",
    }


def test_compose_refuses_to_start_without_the_user_agent(tmp_path: Path) -> None:
    done = compose(tmp_path, "config", "--services", SEC_USER_AGENT=None)

    assert done.returncode != 0
    assert "SEC_USER_AGENT" in done.stderr
    assert "set it in .env" in done.stderr


def test_the_user_agent_reaches_the_worker_and_the_rate_limit_defaults_to_eight(
    tmp_path: Path,
) -> None:
    done = compose(tmp_path, "config", "--format", "json")

    assert done.returncode == 0, done.stderr
    import json

    environment = json.loads(done.stdout)["services"]["worker-io"]["environment"]
    assert environment["SEC_USER_AGENT"] == REQUIRED["SEC_USER_AGENT"]
    assert environment["SEC_MAX_RPS"] == "8"
    assert environment["RAW_DATA_DIR"] == "/data/raw"
