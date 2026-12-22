"""Make the database file of a release from the local database (docs/specs/launch.md 4).

    make release-database

Writes three files to dist/, which Git ignores:

    marketlens-db.dump          the database, without the job history
    marketlens-db.dump.sha256   its checksum, for `shasum -a 256 -c`
    marketlens-db.json          rows of every table, Alembic revision, date of the newest filing

Everybody can download the file, so this reads all of it before it gets its name, and refuses it if
it holds anything private, or anything that would not work on another computer (`problems`). Then
there is no file at all, not even the one of an earlier run. The database is only read.

Afterwards `make restore-check` proves that the file can be restored.
"""

import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import marketlens.db.models  # noqa: E402, F401  (fills Base.metadata)
from marketlens.core.config import Settings, get_settings  # noqa: E402
from marketlens.db.base import Base  # noqa: E402
from marketlens.ingestion.parsers.items import PARSER_VERSION  # noqa: E402
from marketlens.ingestion.sections import FORMS  # noqa: E402

NAME = "marketlens-db.dump"
JOB_HISTORY = "job_runs"  # internal error messages, and nothing a user needs
COMPOSE_POSTGRES = ("docker", "compose", "exec", "-T", "postgres")
# zstd 15 makes the file a third smaller than pg_dump's default, and it restores in seconds.
DUMP = (
    f"exec pg_dump -Fc -Z zstd:15 --no-privileges --exclude-table-data=public.{JOB_HISTORY} "
    '-U "$POSTGRES_USER" "$POSTGRES_DB"'
)
COPY_START = re.compile(rb"COPY public\.(\S+) \((.*)\) FROM stdin;\n")
COPY_END = b"\\.\n"
NULL = "\\N"
BLOCK_BYTES = 8_000_000


class Refused(Exception):
    """There is no file: it was not fit for other people, or could not be made."""


@dataclass
class Contents:
    """What is in a dump, read from the dump itself."""

    rows: dict[str, int] = field(default_factory=dict)
    revision: str | None = None
    newest_filing: str | None = None
    unparsed: int = 0  # downloaded filings the parser still has to read
    private: set[str] = field(default_factory=set)  # the names of what was found, not the values


def private_strings(settings: Settings, machine: Mapping[str, str]) -> dict[str, str]:
    """What must not be in the file, by a name that can be printed."""
    agent = settings.sec_user_agent or ""
    webhook, token = settings.alert_webhook_url, settings.admin_token
    found = {
        "the contact address for the SEC": next((w for w in agent.split() if "@" in w), ""),
        "the database password": unquote(settings.database_url.hosts()[0]["password"] or ""),
        "the Redis password": unquote(settings.redis_url.password or ""),
        "the admin token": token.get_secret_value() if token else "",
        "the webhook for alerts": webhook.get_secret_value() if webhook else "",
        **machine,
    }
    return {name: value.strip("<>()") for name, value in found.items() if value.strip("<>()")}


def machine_strings() -> dict[str, str]:
    """Who works on this computer: the home folder and the name and address in Git's settings."""
    found = {"the home folder": str(Path.home()), "the login name": Path.home().name}
    for key in ("user.name", "user.email"):
        done = subprocess.run(["git", "config", key], cwd=ROOT, capture_output=True, text=True)
        found[f"Git's {key}"] = done.stdout.strip()
    return found


def read_contents(lines: Iterable[bytes], private: Mapping[str, str]) -> Contents:
    """One pass over a dump as SQL text: count its rows and look for the private strings.

    `COPY` writes a row as one line, with a backslash doubled. Upper and lower case are the same.
    """
    contents = Contents()
    needles = {n: v.replace("\\", "\\\\").encode().lower() for n, v in private.items()}
    block: list[bytes] = []
    size = 0

    def search() -> None:
        text = b"".join(block).lower()
        contents.private.update(name for name, needle in needles.items() if needle in text)

    table: str | None = None
    columns: list[str] = []
    for line in lines:
        block.append(line)
        size += len(line)
        if size >= BLOCK_BYTES:
            search()
            block, size = [], 0
        if table is None:
            if start := COPY_START.fullmatch(line):
                table = start[1].decode()
                columns = [name.strip('"') for name in start[2].decode().split(", ")]
                contents.rows[table] = 0
        elif line == COPY_END:
            table = None
        else:
            contents.rows[table] += 1
            if table in ("alembic_version", "filings"):
                values = line.decode().rstrip("\n").split("\t")
                _read_row(contents, dict(zip(columns, values, strict=True)))
    search()
    return contents


def _read_row(contents: Contents, row: Mapping[str, str]) -> None:
    """Note the revision, or what matters of a filing."""
    if "version_num" in row:
        contents.revision = row["version_num"]
        return
    contents.newest_filing = max(contents.newest_filing or "", row["filing_date"])
    if row["form_type"] in FORMS and row["raw_path"] != NULL:
        parsed = row["status"] == "parsed" and row["parser_version"] == PARSER_VERSION
        contents.unparsed += not parsed


def problems(contents: Contents, tables: Collection[str], head: str) -> list[str]:
    """Every reason not to give this file to other people; `tables` are the ones it must have."""
    rows = contents.rows
    found = [f"{name} is in it" for name in sorted(contents.private)]
    found += [f"the table {name} is not one of ours" for name in sorted(rows.keys() - set(tables))]
    if rows.get(JOB_HISTORY):
        found.append(f"the job history is in it: {rows[JOB_HISTORY]} rows")
    needed = sorted(set(tables) - {JOB_HISTORY})
    found += [f"the table {name} is empty" for name in needed if not rows.get(name)]
    if contents.revision != head:
        found.append(
            f"the database is at revision {contents.revision}, not at {head}: run `make migrate`"
        )
    if contents.unparsed:
        # Users do not get the downloaded documents, so they could never parse these.
        found.append(
            f"{contents.unparsed} downloaded filings are not parsed: run `make parse-sections`"
        )
    return found


def newest_revision() -> str:
    return str(ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head())


def _dump(postgres: Sequence[str], file: Path) -> None:
    with file.open("wb") as target:
        done = subprocess.run(
            [*postgres, "sh", "-c", DUMP], cwd=ROOT, stdout=target, stderr=subprocess.PIPE
        )
    if done.returncode != 0:
        raise Refused(f"pg_dump failed:\n{done.stderr.decode()[-2000:]}")


def _sql_text(postgres: Sequence[str], file: Path) -> Iterator[bytes]:
    """The dump as the SQL that restoring it would run, line by line."""
    command = [*postgres, "pg_restore", "-f", "-"]
    with (
        file.open("rb") as source,
        subprocess.Popen(command, cwd=ROOT, stdin=source, stdout=subprocess.PIPE) as process,
    ):
        assert process.stdout is not None
        yield from process.stdout
    if process.returncode != 0:
        raise Refused("pg_restore could not read the dump; its message is above")


def make(
    out: Path,
    settings: Settings,
    machine: Mapping[str, str],
    postgres: Sequence[str] = COMPOSE_POSTGRES,
) -> str:
    """Write the three files into `out` and return a summary, or raise `Refused` and leave none.

    `postgres` is the command that runs something in the database's container, whose
    POSTGRES_USER and POSTGRES_DB say what to dump.
    """
    out.mkdir(parents=True, exist_ok=True)
    checksum, summary = f"{NAME}.sha256", Path(NAME).with_suffix(".json").name
    for name in (NAME, checksum, summary):
        (out / name).unlink(missing_ok=True)
    if settings.sec_user_agent is None:
        raise Refused("set SEC_USER_AGENT in .env: your address cannot be looked for without it")

    with TemporaryDirectory(dir=out, prefix=".making-") as folder:
        work = Path(folder)
        _dump(postgres, work / NAME)
        contents = read_contents(
            _sql_text(postgres, work / NAME), private_strings(settings, machine)
        )
        tables = {*Base.metadata.tables, "alembic_version"}
        if found := problems(contents, tables, newest_revision()):
            raise Refused("\n".join(found))
        rows = {name: contents.rows.get(name, 0) for name in sorted(tables)}
        facts = {
            "made_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "revision": contents.revision,
            "newest_filing": contents.newest_filing,
            "rows": rows,
        }
        (work / summary).write_text(json.dumps(facts, indent=2) + "\n")
        with (work / NAME).open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        (work / checksum).write_text(f"{digest}  {NAME}\n")
        for name in (summary, checksum, NAME):
            (work / name).replace(out / name)
    return (
        f"OK: {out / NAME}, {(out / NAME).stat().st_size / 1e6:.1f} MB, "
        f"{sum(rows.values()):,} rows, newest filing {contents.newest_filing}, "
        f"revision {contents.revision}. Nothing private in it"
    )


if __name__ == "__main__":
    try:
        sys.stdout.write(make(ROOT / "dist", get_settings(), machine_strings()) + "\n")
    except Refused as exc:
        sys.exit(f"REFUSED, no file was made:\n{exc}")
