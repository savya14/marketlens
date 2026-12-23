"""The showcase site: today's data of a few companies (docs/specs/launch.md 7.2).

    make showcase-data                      asks the SEC, so SEC_USER_AGENT must be set
    make showcase-data ARGS=--no-update     the data of the release as it is; asks the SEC nothing

Restores the database file of a release into a throwaway Postgres, keeps the demo companies and
brings them up to date with the functions the workers run. The containers stay, for the half that
builds the pages. The development stack is neither used nor touched: every address comes from the
containers started here, never from .env.

One company that fails stops everything, because a site with half of an update would look complete.
"""

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import yaml
from alembic import command
from alembic.config import Config
from sqlalchemy import select, update

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import sec_check  # noqa: E402
from restore_check import (  # noqa: E402
    CheckFailed,
    docker,
    is_file_of,
    restore,
    wait_until_ready,
)

from marketlens.core.config import Settings  # noqa: E402
from marketlens.core.errors import MarketLensError  # noqa: E402
from marketlens.core.logging import configure_logging  # noqa: E402
from marketlens.db.models import Company  # noqa: E402
from marketlens.db.session import create_engine, create_session_factory  # noqa: E402
from marketlens.ingestion.download import download_filings  # noqa: E402
from marketlens.ingestion.filings import discover_filings  # noqa: E402
from marketlens.ingestion.sections import parse_sections  # noqa: E402
from marketlens.ingestion.xbrl import ingest_company_facts  # noqa: E402

# The release whose database file is the start, and whose install command the site shows.
RELEASE = "v0.2.0-rc.2"
RELEASE_FILES = f"https://github.com/savya14/marketlens/releases/download/{RELEASE}"
DUMP = "marketlens-db.dump"
DEMO_COMPANIES = ("AAPL", "AMZN", "GOOGL", "MSFT", "NVDA")

WORK = ROOT / "dist" / "showcase"  # Git ignores dist/
STATE = "data.json"  # written last, so it is there only when the data is complete
PORTS = {"postgres": "5432", "redis": "6379"}
# httpx tries the next address of a server after this; GitHub's download server has four, and not
# every network reaches all of them.
CONNECT_SECONDS = 5


class Stopped(Exception):
    """There is nothing to publish."""


# --------------------------------------------------------------------------------------
# The containers
# --------------------------------------------------------------------------------------


def container(service: str) -> str:
    return f"marketlens-showcase-{service}"


def start(service: str, *options: str) -> str:
    """Start a service of the stack on a free port of this computer only; return its address."""
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    image = compose["services"][service]["image"]
    name, port = container(service), PORTS[service]
    docker("run", "-d", "--rm", "--name", name, "-p", f"127.0.0.1::{port}", *options, image)
    return address(service)


def address(service: str) -> str:
    return docker("port", container(service), PORTS[service])


def remove_containers() -> None:
    for service in PORTS:
        # Not `docker`, which fails if there is none.
        name = container(service)
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True, check=False)


def settings_for(database: str | None, redis: str, raw_data_dir: Path) -> Settings:
    """Settings for the containers. What is given here wins over the environment and .env; only the
    contact address for the SEC is taken from there."""
    return Settings(
        database_url=f"postgresql+asyncpg://postgres@{database or 'nothing-yet'}/restored",
        redis_url=f"redis://{redis}/0",
        raw_data_dir=raw_data_dir,
    )


# --------------------------------------------------------------------------------------
# The data
# --------------------------------------------------------------------------------------


def release_file(client: httpx.Client, folder: Path) -> Path:
    """The database file of the release; downloaded, unless the whole file is already there."""
    folder.mkdir(parents=True, exist_ok=True)
    dump, checksum = folder / DUMP, folder / f"{DUMP}.sha256"
    fetch(client, checksum)
    if not (dump.is_file() and is_file_of(checksum, dump)):
        fetch(client, dump)
        if not is_file_of(checksum, dump):
            dump.unlink()
            raise Stopped(f"{DUMP} of {RELEASE} arrived damaged or incomplete; it was deleted")
    return dump


def fetch(client: httpx.Client, file: Path) -> None:
    with client.stream("GET", f"{RELEASE_FILES}/{file.name}") as response:
        response.raise_for_status()
        with file.open("wb") as opened:
            for block in response.iter_bytes():
                opened.write(block)


async def keep_companies(settings: Settings, tickers: Sequence[str]) -> None:
    """Take every other company out of the universe: no step asks about it, and no page shows it."""
    engine = create_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            await session.execute(update(Company).values(in_universe=Company.ticker.in_(tickers)))
            kept = await session.scalars(select(Company.ticker).where(Company.in_universe))
            missing = set(tickers) - set(kept)
            if missing:
                raise Stopped(f"not in the database of {RELEASE}: {', '.join(sorted(missing))}")
            await session.commit()
    finally:
        await engine.dispose()


async def bring_up_to_date(
    settings: Settings,
    tickers: Sequence[str],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """The four steps of the daily update (workers/tasks.py), without the queue between them.

    `transport` replaces the HTTP transport, for tests that must not reach the SEC.
    """
    discovered = await discover_filings(settings, transport=transport)
    stop_if("the list of filings could not be read", discovered.failed)
    downloaded = await download_filings(settings, transport=transport)
    stop_if("not downloaded", downloaded.failed)
    parsed = await parse_sections(settings)
    stop_if("not parsed", parsed.failed)
    for ticker in tickers:
        await ingest_company_facts(settings, ticker, transport=transport)
    say(f"new filings: {discovered.inserted}, reports read: {parsed.parsed}")


def stop_if(problem: str, failed: Sequence[str]) -> None:
    if failed:
        raise Stopped(f"{problem}: {', '.join(failed)}")


def ask_the_sec(settings: Settings) -> None:
    """The three questions of launch.md 7.1: they take seconds, everything after them minutes."""
    answers = asyncio.run(sec_check.check(settings))
    for answer in answers:
        say(f"SEC: {answer}")
    if any(answer.problem for answer in answers):
        raise Stopped("the SEC does not answer this computer as needed")


def migrate(settings: Settings) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = str(settings.database_url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


def make_data(*, ask: bool) -> None:
    """The first half: two containers with the data for the pages, and `data.json` about them."""
    remove_containers()
    (WORK / STATE).unlink(missing_ok=True)
    try:
        with TemporaryDirectory() as raw:
            redis = start("redis")
            wait_until_ready(container("redis"), ("redis-cli", "ping"))
            if ask:
                ask_the_sec(settings_for(None, redis, Path(raw)))
            timeout = httpx.Timeout(60, connect=CONNECT_SECONDS)
            with httpx.Client(follow_redirects=True, timeout=timeout) as client:
                dump = release_file(client, WORK)
            # Trust: only this computer reaches it, and what is in it is public.
            postgres = start("postgres", "-e", "POSTGRES_HOST_AUTH_METHOD=trust")
            wait_until_ready(container("postgres"))
            restore(container("postgres"), dump)
            settings = settings_for(postgres, redis, Path(raw))
            migrate(settings)
            asyncio.run(keep_companies(settings, DEMO_COMPANIES))
            if ask:
                asyncio.run(bring_up_to_date(settings, DEMO_COMPANIES))
    except BaseException:
        remove_containers()
        raise
    refreshed = datetime.now(UTC).date().isoformat() if ask else None
    (WORK / STATE).write_text(json.dumps({"release": RELEASE, "refreshed": refreshed}) + "\n")


# --------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------


def say(line: str) -> None:
    sys.stdout.write(f"showcase: {line}\n")
    sys.stdout.flush()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the showcase site")
    halves = parser.add_subparsers(dest="half", required=True)
    data = halves.add_parser("data", help="restore the release's data and bring it up to date")
    data.add_argument("--no-update", action="store_true", help="ask the SEC nothing")
    args = parser.parse_args(argv)
    configure_logging("INFO")
    try:
        make_data(ask=not args.no_update)
        say(f"the data of {', '.join(DEMO_COMPANIES)} is ready")
    except (Stopped, CheckFailed, MarketLensError, httpx.HTTPError) as problem:
        sys.stderr.write(f"showcase: STOPPED: {type(problem).__name__}: {problem}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
