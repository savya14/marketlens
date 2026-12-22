"""Restore a backup into a throwaway Postgres and count its rows (docs/specs/launch.md 4).

    make restore-check FILE=2027-01-10T053000Z.dump

The file of row counts that ops/backup.sh uploads with every dump must lie beside it, with the same
name and `.json`. Needs Docker and nothing else: no running stack, no .env. The container and the
restored data are removed at the end. Exit code 1 if anything differs or cannot be restored.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
READY_TIMEOUT_SECONDS = 60
# The same statement as in ops/backup.sh.
COUNT_ROWS = """
select json_object_agg(relname, (xpath('/row/n/text()',
    query_to_xml(format('select count(*) as n from public.%I', relname), false, true, '')
  ))[1]::text::bigint order by relname)
from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'
"""


class CheckFailed(Exception):
    """The backup is not usable, or this machine cannot check it."""


def differences(expected: dict[str, int], restored: dict[str, int]) -> list[str]:
    """One line for every table whose number of rows is not what the backup recorded."""
    lines = []
    for table in sorted(expected.keys() | restored.keys()):
        want, got = expected.get(table), restored.get(table)
        if want != got:
            lines.append(
                f"{table}: {'no such table' if want is None else want} in the backup, "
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


def wait_until_ready(container: str) -> None:
    """Over TCP: while the image sets itself up, Postgres listens on its socket only."""
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while True:
        try:
            docker("exec", container, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres")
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


def check(dump: Path) -> str:
    """Restore and compare; return the summary or raise `CheckFailed`."""
    counts_file = dump.with_suffix(".json")
    for file in (dump, counts_file):
        if not file.is_file():
            raise CheckFailed(f"{file} does not exist")
    expected = json.loads(counts_file.read_text())
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    image = compose["services"]["postgres"]["image"]
    # Trust: the container is reachable from nowhere and lives for a minute.
    container = docker("run", "-d", "--rm", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", image)
    try:
        wait_until_ready(container)
        restored, revision = restore(container, dump)
    finally:
        docker("rm", "-f", "-v", container)
    if wrong := differences(expected, restored):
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
