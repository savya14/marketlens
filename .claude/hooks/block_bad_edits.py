"""PreToolUse hook on Bash: block `sed -i` and Python heredocs (CLAUDE.md, Working habits).

Reads the hook JSON from stdin. Exit 0 allows the command; exit 2 blocks it and shows stderr to
Claude. Anything unexpected (bad JSON, a missing field) also exits 2, so a surprise never lets a
command through. Standard library only, so there is no tool to be missing.
"""

import json
import re
import sys

SED_IN_PLACE = re.compile(r"\bg?sed\b[^\n|;&]*?\s(?:-[A-Za-z]*i[A-Za-z0-9.]*|--in-place\b)")
# A shell heredoc is `<<` or `<<-`, not the here-string `<<<`.
PYTHON_HEREDOC = re.compile(r"\bpython[0-9.]*\b[^\n|;&]*(?<!<)<<(?!<)")

SED_MESSAGE = (
    "Blocked: `sed -i` edits files in place without a review step. Use the Edit tool for every "
    "in-place edit."
)
HEREDOC_MESSAGE = (
    "Blocked: inline Python heredoc. Write the check to scratch/<name>.py and run it with "
    "`uv run python scratch/<name>.py` (CLAUDE.md, Working habits)."
)


HEREDOC_BODY = re.compile(
    r"(<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n).*?\n[ \t]*\2[ \t]*(?=\n|$)", re.DOTALL
)
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")


def without_text(command: str) -> str:
    """The command with heredoc bodies and quoted strings removed.

    A commit message or a document that talks about `sed -i` is text, not a command.
    """
    return QUOTED.sub("''", HEREDOC_BODY.sub(r"\1", command))


def check(command: str) -> str | None:
    """Return the reason a Bash command is blocked, or None if it may run."""
    if SED_IN_PLACE.search(without_text(command)):
        return SED_MESSAGE
    if PYTHON_HEREDOC.search(command):
        return HEREDOC_MESSAGE
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        command = payload["tool_input"]["command"]
        if not isinstance(command, str):
            raise TypeError("command is not a string")
    except (ValueError, KeyError, TypeError) as error:
        sys.stderr.write(f"Blocked: the hook could not read the command ({error!r}).\n")
        return 2
    reason = check(command)
    if reason:
        sys.stderr.write(reason + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
