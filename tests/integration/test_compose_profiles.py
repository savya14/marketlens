"""What Docker Compose itself makes of our Compose files, using `docker compose config`.

This starts nothing: it only reads the files. An empty env file is passed, so a developer's real
.env does not leak into the result.
"""

import json
import os
import subprocess
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import ROOT

DEFAULT = {"postgres", "redis", "api", "web", "worker-io", "worker-cpu"}

REQUIRED = {
    "POSTGRES_USER": "u",
    "POSTGRES_PASSWORD": "p",
    "POSTGRES_DB": "d",
    "REDIS_PASSWORD": "r",
    "SEC_USER_AGENT": "MarketLens tests@marketlens.test",
}
# Also read by Compose. What the developer's shell has set must not decide a test.
OPTIONAL = {
    "API_PROCESSES",
    "COMPOSE_FILE",
    "COMPOSE_PROFILES",
    "MARKETLENS_PORT",
    "RELEASE",
    "SEC_MAX_RPS",
}

# A release on the user's own computer (docs/specs/launch.md 2).
RELEASE_FILES = ("-f", "docker-compose.yml", "-f", "docker-compose.prod.yml")
SITE = {"postgres", "redis", "api", "web", "caddy"}


def compose(
    tmp_path: Path, *args: str, **overrides: str | None
) -> subprocess.CompletedProcess[str]:
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("")
    env = {k: v for k, v in os.environ.items() if k not in REQUIRED and k not in OPTIONAL}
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


def resolved(tmp_path: Path, *flags: str, **overrides: str | None) -> dict[str, Any]:
    """The whole file as Compose reads it, defaults filled in."""
    done = compose(tmp_path, *flags, "config", "--format", "json", **overrides)
    assert done.returncode == 0, done.stderr
    config: dict[str, Any] = json.loads(done.stdout)
    return config


def test_make_up_starts_the_site_and_the_workers_but_not_the_scheduler(tmp_path: Path) -> None:
    assert services(tmp_path) == DEFAULT


def test_the_scheduler_profile_adds_beat(tmp_path: Path) -> None:
    assert services(tmp_path, "--profile", "scheduler") == DEFAULT | {"beat"}


def test_the_prod_profile_adds_caddy(tmp_path: Path) -> None:
    assert services(tmp_path, "--profile", "prod") == DEFAULT | {"caddy"}


@pytest.mark.parametrize("files", [(), RELEASE_FILES], ids=["development", "release"])
@pytest.mark.parametrize(
    ("service", "setting"), [("caddy", "TRUSTED_PROXY_IPS"), ("web", "WEB_SERVER_IPS")]
)
def test_the_api_knows_caddy_and_web_by_an_address_nobody_else_can_get(
    tmp_path: Path, service: str, setting: str, files: tuple[str, ...]
) -> None:
    config = resolved(tmp_path, *files, "--profile", "prod", RELEASE="v9.9.9")
    address = config["services"][service]["networks"]["edge"]["ipv4_address"]
    (pool,) = config["networks"]["edge"]["ipam"]["config"]

    assert config["services"]["api"]["environment"][setting] == address
    assert ip_address(address) in ip_network(pool["subnet"])
    assert ip_address(address) not in ip_network(pool["ip_range"])


@pytest.mark.parametrize("files", [(), RELEASE_FILES], ids=["development", "release"])
@pytest.mark.parametrize(
    ("setting", "processes"), [({}, "1"), ({"API_PROCESSES": "2"}, "2")], ids=["default", "two"]
)
def test_one_process_serves_the_api_unless_a_setting_says_more(
    tmp_path: Path, setting: dict[str, str], processes: str, files: tuple[str, ...]
) -> None:
    config = resolved(tmp_path, *files, RELEASE="v9.9.9", **setting)

    # The name uvicorn reads it under.
    assert config["services"]["api"]["environment"]["WEB_CONCURRENCY"] == processes


def test_the_public_side_cannot_reach_the_database(tmp_path: Path) -> None:
    config = resolved(tmp_path, "--profile", "prod")["services"]

    assert set(config["web"]["networks"]) == set(config["caddy"]["networks"]) == {"edge"}
    assert set(config["api"]["networks"]) == {"default", "edge"}
    for name in ("postgres", "redis"):
        assert set(config[name]["networks"]) == {"default"}


def test_without_a_user_agent_the_site_starts_and_the_worker_gets_an_empty_one(
    tmp_path: Path,
) -> None:
    # Empty counts as missing: the worker then refuses to start (tests/unit/test_workers.py).
    config = resolved(tmp_path, SEC_USER_AGENT=None)["services"]

    assert set(config) == DEFAULT
    assert config["worker-io"]["environment"]["SEC_USER_AGENT"] == ""


@pytest.mark.parametrize("name", sorted(REQUIRED.keys() - {"SEC_USER_AGENT"}))
def test_compose_refuses_to_start_without_a_password_or_a_database_name(
    tmp_path: Path, name: str
) -> None:
    done = compose(tmp_path, "config", "--services", **{name: None})

    assert done.returncode != 0
    assert name in done.stderr and "set it in .env" in done.stderr


def test_the_user_agent_reaches_the_worker_and_the_rate_limit_defaults_to_eight(
    tmp_path: Path,
) -> None:
    environment = resolved(tmp_path)["services"]["worker-io"]["environment"]
    assert environment["SEC_USER_AGENT"] == REQUIRED["SEC_USER_AGENT"]
    assert environment["SEC_MAX_RPS"] == "8"
    assert environment["RAW_DATA_DIR"] == "/data/raw"


def release(tmp_path: Path, **overrides: str | None) -> dict[str, Any]:
    return resolved(tmp_path, *RELEASE_FILES, **{"RELEASE": "v9.9.9", **overrides})


def test_a_release_starts_the_site_without_updates_and_without_a_user_agent(tmp_path: Path) -> None:
    assert set(release(tmp_path, SEC_USER_AGENT=None)["services"]) == SITE


def test_the_updates_profile_adds_the_two_workers_to_a_release(tmp_path: Path) -> None:
    config = release(tmp_path, COMPOSE_PROFILES="updates")["services"]

    assert set(config) == SITE | {"worker-io", "worker-cpu"}
    assert config["worker-io"]["environment"]["SEC_USER_AGENT"] == REQUIRED["SEC_USER_AGENT"]


def test_only_a_release_updates_its_data_by_itself(tmp_path: Path) -> None:
    released = release(tmp_path, COMPOSE_PROFILES="updates")["services"]["worker-io"]
    developed = resolved(tmp_path, UPDATE_ON_OPEN="true")["services"]["worker-io"]

    assert released["environment"]["UPDATE_ON_OPEN"] == "true"
    assert "UPDATE_ON_OPEN" not in developed["environment"]


def test_a_release_is_reachable_from_this_computer_only_and_through_caddy_only(
    tmp_path: Path,
) -> None:
    config = release(tmp_path, COMPOSE_PROFILES="updates,scheduler")["services"]
    published = {name: s["ports"] for name, s in config.items() if s.get("ports")}

    assert set(published) == {"caddy"}
    (port,) = published["caddy"]
    assert (port["host_ip"], port["published"], port["target"]) == ("127.0.0.1", "8080", 80)


def test_the_port_of_a_release_can_be_changed(tmp_path: Path) -> None:
    (port,) = release(tmp_path, MARKETLENS_PORT="9000")["services"]["caddy"]["ports"]

    assert (port["host_ip"], port["published"]) == ("127.0.0.1", "9000")


def test_a_release_runs_finished_images_of_one_tag_and_builds_nothing(tmp_path: Path) -> None:
    config = release(tmp_path, COMPOSE_PROFILES="updates,scheduler")["services"]
    ours = {name: s["image"] for name, s in config.items() if "marketlens" in s["image"]}

    assert not [name for name, s in config.items() if "build" in s]
    app = "ghcr.io/savya14/marketlens-app:v9.9.9"
    web = "ghcr.io/savya14/marketlens-web:v9.9.9"
    assert ours == {
        "api": app,
        "worker-io": app,
        "worker-cpu": app,
        "beat": app,
        "web": web,
    }


def test_a_release_needs_its_tag(tmp_path: Path) -> None:
    done = compose(tmp_path, *RELEASE_FILES, "config", "--services")

    assert done.returncode != 0
    assert "RELEASE" in done.stderr


def test_a_release_cannot_touch_the_development_database(tmp_path: Path) -> None:
    ours, development = release(tmp_path), resolved(tmp_path)
    volumes = [{v["name"] for v in config["volumes"].values()} for config in (ours, development)]

    assert ours["name"] != development["name"]
    assert volumes[0] and volumes[1] and not volumes[0] & volumes[1]


def test_a_release_and_the_development_stack_can_run_side_by_side(tmp_path: Path) -> None:
    """Docker refuses a network that overlaps another, even one whose containers are stopped."""
    pools = [
        ip_network(config["networks"]["edge"]["ipam"]["config"][0]["subnet"])
        for config in (release(tmp_path), resolved(tmp_path, "--profile", "prod"))
    ]

    assert not pools[0].overlaps(pools[1])


def test_the_database_of_a_release_reports_no_usage(tmp_path: Path) -> None:
    command = release(tmp_path)["services"]["postgres"]["command"]

    assert command == ["postgres", "-c", "timescaledb.telemetry_level=off"]


def test_the_workers_of_a_release_share_documents_in_a_volume_not_a_host_folder(
    tmp_path: Path,
) -> None:
    config = release(tmp_path, COMPOSE_PROFILES="updates")["services"]

    for name in ("worker-io", "worker-cpu"):
        (mount,) = config[name]["volumes"]
        assert (mount["type"], mount["source"], mount["target"]) == (
            "volume",
            "rawdata",
            "/data/raw",
        )


def test_a_release_restarts_after_a_crash_but_not_when_docker_starts(tmp_path: Path) -> None:
    config = release(tmp_path, COMPOSE_PROFILES="updates,scheduler")["services"]

    assert {s["restart"] for s in config.values()} == {"on-failure:5"}
