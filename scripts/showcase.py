"""The showcase site: finished pages with today's data of a few companies (spec launch.md 7.2).

    make showcase                      asks the SEC, so SEC_USER_AGENT must be set
    make showcase ARGS=--no-update     the data of the release as it is; asks the SEC nothing

It has two halves, each a command of its own:

data    Restores the database file of a release into a throwaway Postgres, keeps the demo companies
        and brings them up to date with the functions the workers run. The containers stay.
pages   Starts the API on that data, builds the pages of web/showcase/, checks them, puts them into
        dist/showcase/marketlens/ and removes the containers.

They are apart because the second one runs the code of several hundred npm packages: it is never
given the contact address that the first one needs. The development stack is neither used nor
touched: every address comes from the containers started here, never from .env.

One company that fails stops everything, because a site with half of an update would look complete.
"""

import argparse
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from html.parser import HTMLParser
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
BASE_PATH = (
    "/marketlens/"  # https://savya14.github.io/marketlens/, as in web/showcase/next.config.ts
)
SITE = WORK / BASE_PATH.strip("/")
BUILT = ROOT / "web" / "showcase" / "out"
# On every page (web/showcase/app/layout.tsx).
ADVICE = "Research only, not investment advice."
PORTS = {"postgres": "5432", "redis": "6379"}
# httpx tries the next address of a server after this; GitHub's download server has four, and not
# every network reaches all of them.
CONNECT_SECONDS = 5
API_START_SECONDS = 60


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
# The pages
# --------------------------------------------------------------------------------------


def make_pages() -> None:
    """The second half: the pages of the data that the first half left in the containers."""
    if not (WORK / STATE).is_file():
        raise Stopped("there is no data to build from; run `make showcase`, which makes it first")
    state = json.loads((WORK / STATE).read_text())
    try:
        with running_api(address("postgres"), address("redis")) as api:
            build(api, state)
        problems = problems_of(BUILT, DEMO_COMPANIES)
        for problem in problems:
            say(f"WRONG: {problem}")
        if problems:
            raise Stopped(f"the pages have {len(problems)} problems; none was handed over")
        # Only now, so a failure leaves the pages of the last success and none that look new.
        shutil.rmtree(SITE, ignore_errors=True)
        shutil.copytree(BUILT, SITE)
        # Published with the pages: the second start of the day reads it (showcase.yml).
        shutil.copy(WORK / STATE, SITE / STATE)
    finally:
        remove_containers()
        (WORK / STATE).unlink()


def environment(**added: str) -> dict[str, str]:
    """What a child process is told: what it needs to run, and nothing else that is set here."""
    kept = ("PATH", "HOME", "TMPDIR", "LANG", "CI")
    return {name: os.environ[name] for name in kept if name in os.environ} | added


@contextmanager
def running_api(postgres: str, redis: str) -> Iterator[str]:
    """The API on a free port of this computer, for as long as the pages are built."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    settings = environment(
        DATABASE_URL=f"postgresql+asyncpg://postgres@{postgres}/restored",
        REDIS_URL=f"redis://{redis}/0",
        LOG_LEVEL="WARNING",
        PUBLIC_RATE_LIMIT_PER_MINUTE="10000",  # the only visitor is the build
    )
    command = [sys.executable, "-m", "uvicorn", "marketlens.api.main:app", "--port", str(port)]
    with subprocess.Popen([*command, "--log-level", "warning"], cwd=ROOT, env=settings) as process:
        try:
            url = f"http://127.0.0.1:{port}"
            wait_for_api(process, url)
            yield url
        finally:
            process.terminate()


def wait_for_api(process: subprocess.Popen[bytes], url: str) -> None:
    deadline = time.monotonic() + API_START_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise Stopped(f"the API ended with exit code {process.returncode}")
        try:
            if httpx.get(f"{url}/health").is_success:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.2)
    raise Stopped(f"the API was not ready after {API_START_SECONDS} s")


def build(api: str, state: dict[str, str | None]) -> None:
    settings = environment(
        API_BASE_URL=api,
        SHOWCASE_RELEASE=state["release"] or "",
        SHOWCASE_REFRESHED=state["refreshed"] or "",
        NEXT_TELEMETRY_DISABLED="1",
    )
    command = ["npm", "--prefix", "web", "run", "build:showcase"]
    if subprocess.run(command, cwd=ROOT, env=settings, check=False).returncode:
        raise Stopped("the pages could not be built; the reason is above")


class Page(HTMLParser):
    """What the check needs of a page: the text a reader sees, the rows of its tables, and every
    address inside the site that it links to or loads."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.text = ""
        self.rows: list[list[str]] = []
        self.addresses: set[str] = set()
        self._hidden = False  # inside a script, where Next repeats the whole page
        self._cell = False  # inside a cell of a table
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._hidden = tag in ("script", "style")
        if tag == "tr":
            self.rows.append([])
            self._cell = False
        elif tag in ("td", "th") and self.rows:
            self.rows[-1].append("")
            self._cell = True
        for name, value in attrs:
            if name in ("href", "src", "poster") and value and value.startswith("/"):
                self.addresses.add(value.split("#")[0].split("?")[0])

    def handle_endtag(self, tag: str) -> None:
        self._hidden = False
        if tag in ("td", "th"):
            self._cell = False

    def handle_data(self, data: str) -> None:
        if self._hidden:
            return
        self.text += data
        if self._cell:
            self.rows[-1][-1] += data


def problems_of(site: Path, tickers: Sequence[str]) -> list[str]:
    """Everything that is wrong with the finished pages, in words; nothing means publish."""
    pages = {
        file.relative_to(site).as_posix(): Page(file.read_text())
        for file in sorted(site.rglob("*.html"))
    }
    companies = {f"companies/{ticker}/index.html": ticker for ticker in tickers}
    expected = ["index.html", "404.html", "compare/index.html", *companies]
    problems = [f"{name} is missing" for name in expected if name not in pages]
    for name, page in pages.items():
        if ADVICE not in page.text:
            problems.append(f"{name} does not say: {ADVICE}")
        dead = [address for address in sorted(page.addresses) if not leads_somewhere(site, address)]
        problems += [f"{name} links to {address}, which is not there" for address in dead]
    for name, ticker in companies.items():
        if name not in pages:
            continue
        if not any(address.startswith(f"{BASE_PATH}filings/") for address in pages[name].addresses):
            problems.append(f"{ticker} has no report")
        if not has_newest_revenue(pages[name]):
            problems.append(f"{ticker} has no revenue for its newest year")
    return problems


def leads_somewhere(site: Path, address: str) -> bool:
    if not address.startswith(BASE_PATH):
        return False
    file = site / address.removeprefix(BASE_PATH)
    return file.is_file() or (file / "index.html").is_file()


def has_newest_revenue(company: Page) -> bool:
    """The newest year is the first column, and a value that is missing is a dash."""
    return any(
        len(row) > 1 and row[0].startswith("Revenue") and any(c.isdigit() for c in row[1])
        for row in company.rows
    )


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
    halves.add_parser("pages", help="build and check the pages of that data")
    args = parser.parse_args(argv)
    configure_logging("INFO")
    try:
        if args.half == "data":
            make_data(ask=not args.no_update)
            say(f"the data of {', '.join(DEMO_COMPANIES)} is ready")
        else:
            make_pages()
            say(f"the pages are in {SITE.relative_to(ROOT)}/")
    except (Stopped, CheckFailed, MarketLensError, httpx.HTTPError) as problem:
        sys.stderr.write(f"showcase: STOPPED: {type(problem).__name__}: {problem}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
