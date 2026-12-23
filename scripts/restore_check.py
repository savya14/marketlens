"""Restore the database file of a release into a throwaway Postgres (docs/specs/launch.md 4).

    make restore-check                      # dist/marketlens-db.dump
    make restore-check FILE=some/other.dump

Its checksum, the rows of every table and the Alembic revision must be the ones in the two files
that scripts/release_database.py writes beside it. Needs Docker and nothing else: no running stack,
no .env. The container and the restored data are removed at the end. Exit code 1 if anything differs
or cannot be restored.
"""

import hashlib
import json
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
READY_TIMEOUT_SECONDS = 60
# Over TCP: while the image sets itself up, Postgres listens on its socket only.
POSTGRES_READY = ("pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres")
COUNT_ROWS = """
select json_object_agg(relname, (xpath('/row/n/text()',
    query_to_xml(format('select count(*) as n from public.%I', relname), false, true, '')
  ))[1]::text::bigint order by relname)
from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'
"""


class CheckFailed(Exception):
    """The file is not usable, or this machine cannot check it."""


def differences(expected: dict[str, int], restored: dict[str, int]) -> list[str]:
    """One line for every table whose number of rows is not the recorded one."""
    lines = []
    for table in sorted(expected.keys() | restored.keys()):
        want, got = expected.get(table), restored.get(table)
        if want != got:
            lines.append(
                f"{table}: {'no such table' if want is None else want} recorded, "
                f"{'no such table' if got is None else got} restored"
            )
    return lines


def docker(*args: str, stdin: Path | None = None) -> str:
    """Run a docker command, with a file as its input if given, and return its output."""
    with (stdin or Path("/dev/null")).open("rb") as source:
        done = subprocess.run(["docker", *args], stdin=source, capture_output=True, check=False)
    if done.returncode != 0:
        raise CheckFailed(f"docker {args[0]} failed:\n{done.stderr.decode()[-2000:]}")
    return done.stdout.decode().strip()


def wait_until_ready(container: str, question: Sequence[str] = POSTGRES_READY) -> None:
    """Ask inside the container until the command succeeds."""
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while True:
        try:
            docker("exec", container, *question)
            return
        except CheckFailed:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def restore(container: str, dump: Path) -> tuple[dict[str, int], str]:
    """Restore the dump into a new database; return its row counts and its Alembic revision."""

    def sql(statement: str) -> str:
        psql = ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-U", "postgres"]
        return docker("exec", container, *psql, "-d", "restored", "-c", statement)

    docker("exec", container, "createdb", "-U", "postgres", "restored")
    # TimescaleDB's own procedure: its catalog may only be filled between these two calls.
    sql("create extension if not exists timescaledb")
    sql("select timescaledb_pre_restore()")
    options = ["--no-owner", "--exit-on-error", "-U", "postgres", "-d", "restored"]
    docker("exec", "-i", container, "pg_restore", *options, stdin=dump)
    sql("select timescaledb_post_restore()")
    return json.loads(sql(COUNT_ROWS)), sql("select version_num from alembic_version")


def is_file_of(checksum_file: Path, dump: Path) -> bool:
    """Whether the dump is the file that the checksum was made for, and whole."""
    with dump.open("rb") as opened:
        digest = hashlib.file_digest(opened, "sha256").hexdigest()
    return checksum_file.read_text().split() == [digest, dump.name]


def check(dump: Path) -> str:
    """Restore and compare; return the summary or raise `CheckFailed`."""
    facts_file, checksum_file = dump.with_suffix(".json"), dump.with_name(f"{dump.name}.sha256")
    for file in (dump, facts_file, checksum_file):
        if not file.is_file():
            raise CheckFailed(f"{file} does not exist")
    if not is_file_of(checksum_file, dump):
        raise CheckFailed(f"{dump.name} is not the file that {checksum_file.name} was made for")
    expected = json.loads(facts_file.read_text())
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    image = compose["services"]["postgres"]["image"]
    # Trust: the container is reachable from nowhere and lives for a minute.
    container = docker("run", "-d", "--rm", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", image)
    try:
        wait_until_ready(container)
        restored, revision = restore(container, dump)
    finally:
        docker("rm", "-f", "-v", container)
    wrong = differences(expected["rows"], restored)
    if revision != expected["revision"]:
        wrong.append(f"Alembic revision: {expected['revision']} recorded, {revision} restored")
    if wrong:
        raise CheckFailed("the restored database differs:\n" + "\n".join(wrong))
    return (
        f"OK: {dump.name} restores. {len(restored)} tables, {sum(restored.values()):,} rows, "
        f"all as recorded; Alembic revision {revision}"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: make restore-check FILE=<dump>")
    try:
        sys.stdout.write(check(Path(sys.argv[1])) + "\n")
    except CheckFailed as exc:
        sys.exit(f"FAILED: {exc}")
