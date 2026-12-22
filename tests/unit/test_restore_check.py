"""scripts/restore_check.py: the comparison, and what it refuses before it starts a container."""

from pathlib import Path

import pytest

from tests.helpers import load_script

script = load_script("restore_check")


def test_equal_counts_have_no_differences() -> None:
    assert script.differences({"a": 1, "b": 0}, {"b": 0, "a": 1}) == []


def test_every_kind_of_difference_is_named() -> None:
    lines = script.differences({"fewer": 5, "lost": 0}, {"fewer": 4, "new": 2})
    assert lines == [
        "fewer: 5 recorded, 4 restored",
        "lost: 0 recorded, no such table restored",
        "new: no such table recorded, 2 restored",
    ]


def test_the_facts_and_the_checksum_must_lie_beside_the_dump(tmp_path: Path) -> None:
    dump = tmp_path / "x.dump"
    for name in ("x.dump", "x.json", "x.dump.sha256"):
        with pytest.raises(script.CheckFailed, match=f"{name} does not exist"):
            script.check(dump)
        (tmp_path / name).write_text("{}")


def test_another_file_than_the_checksum_was_made_for_is_refused(tmp_path: Path) -> None:
    (tmp_path / "x.dump").write_bytes(b"half of the downlo")
    (tmp_path / "x.json").write_text("{}")
    (tmp_path / "x.dump.sha256").write_text(f"{'0' * 64}  x.dump\n")

    with pytest.raises(script.CheckFailed, match=r"x\.dump is not the file that x\.dump\.sha256"):
        script.check(tmp_path / "x.dump")
