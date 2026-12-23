"""The rules of the test of a published release (spec launch.md 11.1): it does what a visitor does,
and it can do nothing else."""

import re
from typing import Any

import yaml

from tests.helpers import ROOT

FILE = ROOT / ".github" / "workflows" / "release-check.yml"
WORKFLOW: dict[Any, Any] = yaml.safe_load(FILE.read_text())
[JOB] = WORKFLOW["jobs"].values()
STEPS: list[dict[str, Any]] = JOB["steps"]
TRIGGERS: dict[str, Any] = WORKFLOW[True]  # YAML reads the key `on` as true


def test_a_pre_release_is_tested_too() -> None:
    # `released` would skip a pre-release, which must be tested before it is the latest release.
    assert TRIGGERS["release"] == {"types": ["published"]}
    assert set(TRIGGERS) == {"release", "workflow_dispatch"}


def test_it_installs_before_anything_of_the_repository_is_there() -> None:
    assert "install.sh" in STEPS[0]["run"]
    assert "uses" not in STEPS[0]


def test_a_download_that_fails_fails_the_step() -> None:
    # GitHub's own default has no pipefail; `shell: bash` adds it.
    assert WORKFLOW["defaults"]["run"]["shell"] == "bash"
    assert not any("shell" in step or "continue-on-error" in step for step in STEPS)


def test_it_has_no_secret_no_rights_and_no_address_for_the_sec() -> None:
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert "permissions" not in JOB
    assert "secrets." not in str(WORKFLOW)
    assert "MARKETLENS_SEC_EMAIL" not in str(WORKFLOW)


def test_no_text_from_outside_becomes_part_of_a_script() -> None:
    assert not any("${{" in step.get("run", "") for step in STEPS)


def test_every_action_is_pinned_to_a_commit() -> None:
    used = [step["uses"] for step in STEPS if "uses" in step]

    assert used
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action) for action in used)
