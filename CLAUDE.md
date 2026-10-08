\# MarketLens — instructions for Claude

\## Source of truth

\- Product scope: docs/[PRD.md](http://PRD.md). Technical design: docs/[TRD.md](http://TRD.md). Follow them; if something in them seems wrong, say so and ask instead of silently deviating.

\- Work only on the current build-plan week (TRD section 12). Do not build ahead.

\## How we work

\- Always propose a plan and wait for my approval before writing code.

\- Small changes: one logical step per change, so each can be its own commit.

\- After each change, explain what you did and why in a few sentences, including anything you chose not to do.

\- Never add a dependency, service or file outside the TRD layout without asking.

\- At the start of each session, read docs/STATUS.md. At the end of each step, update it, including the Next prompt section.

\- Never push, and never open, update or merge a PR, without my explicit approval for that specific action.

\## Working habits

\- No inline Python heredocs (`uv run python - <<'EOF'`). Write throwaway checks to scratch/<name>.py (gitignored) and run them with `uv run python scratch/<name>.py`. Put each step's checks into one script instead of several separate commands.

\## Code rules

\- Python 3.12, uv, ruff, mypy --strict on src/, pytest. Type hints everywhere.

\- Follow the repo layout in TRD section 2 and the dependency direction (core/db at the bottom; api/workers on top; the Next.js web/ app per ADR-014 talks only to the API).

\- Config only through the pydantic-settings Settings class; no secrets in code.

\- Every new function with logic gets a test.

\## Modules I write myself

\- retrieval/ hybrid search, changes/ risk matcher.

\- For these, do not write the implementation. Review my code, point out bugs and edge cases, and suggest tests.

\- Exception: Claude implements ingestion/parsers/[items.py](http://items.py) (my decision, 2026-10-05), in stages, with small typed functions whose docstrings name the spec section, so I can explain every line.
