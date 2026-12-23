"""The rules that keep the contact address out of reach (spec launch.md 7.1).

GitHub shows the logs of a public repository to everybody, and anybody can open a pull request.
"""

from typing import Any

import yaml

from tests.helpers import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"
WORKFLOW: dict[Any, Any] = yaml.safe_load((WORKFLOWS / "showcase.yml").read_text())
SECRET = "secrets.SEC_CONTACT_EMAIL"
JOB: dict[str, Any] = WORKFLOW["jobs"]["sec"]


def test_it_starts_by_hand_and_by_the_clock_only() -> None:
    assert set(WORKFLOW[True]) == {
        "workflow_dispatch",
        "schedule",
    }  # YAML reads the key `on` as true


def test_only_the_step_that_asks_the_sec_gets_the_secret() -> None:
    steps = [step for job in WORKFLOW["jobs"].values() for step in job["steps"]]
    holders = [step["name"] for step in steps if SECRET in str(step)]

    assert holders == ["Ask the SEC"]
    assert str(WORKFLOW).count("secrets.") == 1
    assert SECRET not in (WORKFLOWS / "ci.yml").read_text()  # it runs for pull requests


def test_it_can_change_nothing_in_the_repository() -> None:
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in WORKFLOW["jobs"].values())


def test_one_machine_at_a_time_asks_the_sec() -> None:
    assert WORKFLOW["concurrency"] == {"group": "showcase"}
    assert JOB["strategy"]["max-parallel"] == 1
    assert JOB["strategy"]["fail-fast"] is False  # every machine is an answer


def test_redis_is_the_image_of_the_stack() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())

    assert JOB["services"]["redis"]["image"] == compose["services"]["redis"]["image"]
