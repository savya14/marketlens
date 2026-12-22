"""scripts/restore_check.py: the comparison, and what it refuses before it starts a container."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from tests.helpers import ROOT

SCRIPT = ROOT / "scripts" / "restore_check.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("restore_check", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = load_script()


def test_equal_counts_have_no_differences() -> None:
    assert script.differences({"a": 1, "b": 0}, {"b": 0, "a": 1}) == []


def test_every_kind_of_difference_is_named() -> None:
    lines = script.differences({"fewer": 5, "lost": 0}, {"fewer": 4, "new": 2})
    assert lines == [
        "fewer: 5 in the backup, 4 restored",
        "lost: 0 in the backup, no such table restored",
        "new: no such table in the backup, 2 restored",
    ]


def test_the_counts_must_lie_beside_the_dump(tmp_path: Path) -> None:
    dump = tmp_path / "x.dump"
    with pytest.raises(script.CheckFailed, match=r"x\.dump does not exist"):
        script.check(dump)
    dump.write_bytes(b"")
    with pytest.raises(script.CheckFailed, match=r"x\.json does not exist"):
        script.check(dump)


def test_rows_are_counted_as_the_backup_counts_them() -> None:
    """Two copies of one statement, in Bash and in Python: they must stay the same."""
    backup = " ".join((ROOT / "ops" / "backup.sh").read_text().split())
    assert " ".join(script.COUNT_ROWS.split()) + ";" in backup
