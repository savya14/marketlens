"""The rules of the daily refresh (spec launch.md 7.1 and 7.2): who sees the contact address, and
who may publish.

GitHub shows the logs of a public repository to everybody, and anybody can open a pull request.
"""

import re
from typing import Any

import yaml

from tests.helpers import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"
WORKFLOW: dict[Any, Any] = yaml.safe_load((WORKFLOWS / "showcase.yml").read_text())
SECRET = "secrets.SEC_CONTACT_EMAIL"
JOBS: dict[str, Any] = WORKFLOW["jobs"]
TRIGGERS: dict[str, Any] = WORKFLOW[True]  # YAML reads the key `on` as true


def steps_of(job: str) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = JOBS[job]["steps"]
    return steps


def position(job: str, text: str) -> int:
    [found] = [number for number, step in enumerate(steps_of(job)) if text in str(step)]
    return found


def test_it_starts_by_hand_and_by_the_clock_only() -> None:
    assert set(TRIGGERS) == {"workflow_dispatch", "schedule"}


def test_only_the_step_that_asks_the_sec_gets_the_secret() -> None:
    holders = [step.get("name") for job in JOBS for step in steps_of(job) if SECRET in str(step)]

    assert holders == ["Make the data"]
    assert str(WORKFLOW).count("secrets.") == 1
    assert SECRET not in (WORKFLOWS / "ci.yml").read_text()  # it runs for pull requests


def test_no_npm_package_is_there_before_the_secret_was_used() -> None:
    asked = position("refresh", SECRET)

    assert asked < position("refresh", "setup-node") < position("refresh", "npm --prefix web ci")
    assert not any("npm" in str(step) for step in steps_of("refresh")[: asked + 1])


def test_only_the_job_that_publishes_may_change_something() -> None:
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert {job for job in JOBS if "permissions" in JOBS[job]} == {"publish"}
    assert JOBS["publish"]["permissions"] == {"pages": "write", "id-token": "write"}
    # Nothing of ours, so nothing we could break gets these rights.
    assert [step["uses"].split("@")[0] for step in steps_of("publish")] == ["actions/deploy-pages"]


def test_only_checked_pages_of_main_are_published() -> None:
    assert "needs.refresh.result == 'success'" in JOBS["publish"]["if"]
    assert "github.ref == 'refs/heads/main'" in JOBS["publish"]["if"]
    assert position("refresh", "showcase.py pages") < position("refresh", "upload-pages-artifact")
    assert str(JOBS).count("continue-on-error") == 0


def test_the_second_start_of_a_day_is_the_one_that_may_end_early() -> None:
    first, second = [entry["cron"] for entry in TRIGGERS["schedule"]]
    [question] = steps_of("due")

    assert question["if"] == f"github.event.schedule == '{second}'"
    assert first != second


def test_one_run_at_a_time_asks_the_sec() -> None:
    assert WORKFLOW["concurrency"] == {"group": "showcase"}


def test_every_action_is_pinned_to_a_commit() -> None:
    used = [step["uses"] for job in JOBS for step in steps_of(job) if "uses" in step]

    assert used
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action) for action in used)
