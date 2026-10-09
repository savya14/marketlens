"""The PreToolUse hook that blocks `sed -i` and Python heredocs, run the way Claude Code runs it."""

import json
import subprocess
import sys

import pytest

from tests.helpers import ROOT

SCRIPT = ROOT / ".claude" / "hooks" / "block_bad_edits.py"
SETTINGS = ROOT / ".claude" / "settings.json"


def run_hook(stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True, check=False
    )


def run_command(command: str) -> subprocess.CompletedProcess[str]:
    return run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))


BLOCKED = [
    "sed -i 's/a/b/' file.py",
    "sed -i '' 's/a/b/' file.py",
    "sed -i.bak 's/a/b/' file.py",
    "sed -ni '5,9p' file.py",
    "sed -Ei 's/a+/b/' file.py",
    "sed -n -i 's/a/b/' file.py",
    "sed --in-place 's/a/b/' file.py",
    "gsed -i '12d' file.py",
    "cd src && sed -i '3s/x/y/' f.py",
    "grep x f | sed -i 's/a/b/' g",
    "python3 - <<'EOF'\nprint(1)\nEOF",
    "python <<EOF\nprint(1)\nEOF",
    "uv run python - <<'EOF'\nprint(1)\nEOF",
    "uv run python3.12 -  <<-EOF\n\tprint(1)\nEOF",
    "cd x && uv run python - <<'EOF'\nEOF",
]
ALLOWED = [
    "sed -n '5,9p' file.py",
    "sed -e 's/a/b/' file.py",
    "sed 's/a/b/' file.py > out.py",
    "echo 'use sed -i never' | wc -l",
    'git commit -m "stop using sed -i"',
    "git commit -m \"$(cat <<'EOF'\nfix: no more sed -i here\n\nit's done\nEOF\n)\"",
    "cat > docs/a.md <<'EOF'\nsed -i 's/a/b/' x  (don't)\nEOF\nls",
    "grep -i x file | sed -n 1p",
    "uv run python scratch/check.py",
    "python3 -c 'print(1)'",
    "cat > scratch/a.py <<'EOF'\nprint(1)\nEOF",
    "python3 script.py <<< 'one line'",
    "git commit -m 'fix' && make test",
]


@pytest.mark.parametrize("command", BLOCKED)
def test_a_sed_in_place_edit_or_python_heredoc_is_blocked_with_a_reason(command: str) -> None:
    done = run_command(command)

    assert done.returncode == 2
    assert done.stderr.startswith("Blocked:")
    assert "Edit tool" in done.stderr or "scratch" in done.stderr


@pytest.mark.parametrize("command", ALLOWED)
def test_other_commands_pass(command: str) -> None:
    done = run_command(command)

    assert (done.returncode, done.stderr) == (0, "")


@pytest.mark.parametrize(
    "stdin",
    ["", "not json", "{}", '{"tool_input": {}}', '{"tool_input": {"command": 5}}', "[1]"],
)
def test_input_the_hook_cannot_read_is_blocked_not_allowed(stdin: str) -> None:
    done = run_hook(stdin)

    assert done.returncode == 2 and "could not read" in done.stderr


def test_the_two_messages_name_the_alternative() -> None:
    assert "Edit tool" in run_command("sed -i x f").stderr
    assert "scratch/<name>.py" in run_command("python - <<EOF\nEOF").stderr


def test_the_hook_is_registered_on_bash_and_a_missing_interpreter_blocks_too() -> None:
    entry = json.loads(SETTINGS.read_text())["hooks"]["PreToolUse"][0]
    command = entry["hooks"][0]["command"]

    assert entry["matcher"] == "Bash" and entry["hooks"][0]["type"] == "command"
    payload = json.dumps({"tool_input": {"command": "sed -i x f"}})
    env = {"CLAUDE_PROJECT_DIR": str(ROOT), "PATH": ""}
    # With no python3 on PATH the shell reports 127, which Claude Code would treat as "allow";
    # the `|| exit 2` in the registered command turns that into a block.
    done = subprocess.run(
        ["/bin/sh", "-c", command], input=payload, env=env, capture_output=True, text=True
    )
    assert done.returncode == 2
