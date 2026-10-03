import asyncio
import hashlib
import json
import lzma
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
import yaml
from alembic import command
from alembic.config import Config
from redis.asyncio import Redis
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

from marketlens.db.session import create_engine

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.yml"
SEC_FIXTURES = ROOT / "tests" / "fixtures" / "sec"
FILINGS_FIXTURES = ROOT / "tests" / "fixtures" / "filings"


@pytest.fixture(scope="session")
def postgres_image() -> str:
    """The image Compose runs, so tests and the local stack cannot drift apart."""
    compose = yaml.safe_load(COMPOSE_FILE.read_text())
    return str(compose["services"]["postgres"]["image"])


@pytest.fixture(scope="session")
def postgres_container(postgres_image: str) -> Iterator[PostgresContainer]:
    with PostgresContainer(
        postgres_image, username="test", password="test", dbname="test", driver="asyncpg"
    ) as container:
        yield container


@pytest.fixture(scope="session")
def make_alembic_config() -> Callable[[str], Config]:
    """Build an Alembic Config that targets the given database URL."""

    def make(url: str) -> Config:
        config = Config(str(ROOT / "alembic.ini"))
        config.attributes["database_url"] = url
        config.attributes["configure_logger"] = False
        return config

    return make


@pytest.fixture(scope="session")
def database_url(
    postgres_container: PostgresContainer, make_alembic_config: Callable[[str], Config]
) -> str:
    """URL of a throwaway database migrated to head once per test session.

    Sync on purpose: alembic's env.py calls asyncio.run, which cannot run inside a running
    event loop.
    """
    url = postgres_container.get_connection_url()
    command.upgrade(make_alembic_config(url), "head")
    return url


async def _run_autocommit(url: str, statement: str) -> None:
    engine = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            await connection.exec_driver_sql(statement)
    finally:
        await engine.dispose()


@pytest.fixture
def fresh_database_url(database_url: str) -> Iterator[str]:
    """URL of a new, empty database in the same container, dropped after the test.

    For tests that migrate up and down, which must not touch the shared database.
    """
    name = f"fresh_{uuid.uuid4().hex[:12]}"
    asyncio.run(_run_autocommit(database_url, f'CREATE DATABASE "{name}"'))
    url = make_url(database_url).set(database=name).render_as_string(hide_password=False)
    try:
        yield url
    finally:
        asyncio.run(_run_autocommit(database_url, f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def migrated_database_url(
    fresh_database_url: str, make_alembic_config: Callable[[str], Config]
) -> str:
    """URL of a new database migrated to head, dropped after the test.

    For code that opens its own session and commits, which the rolled-back `db_session` cannot
    isolate. Sync for the same reason as `database_url`.
    """
    command.upgrade(make_alembic_config(fresh_database_url), "head")
    return fresh_database_url


@pytest_asyncio.fixture
async def db_session(database_url: str) -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after the test.

    The session joins an outer transaction through a savepoint, so tests may commit or hit
    IntegrityError without leaking rows into other tests.
    """
    engine = create_engine(database_url)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            session = AsyncSession(
                bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
            )
            try:
                yield session
            finally:
                await session.close()
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def redis_image() -> str:
    """The image Compose runs, so tests and the local stack cannot drift apart."""
    compose = yaml.safe_load(COMPOSE_FILE.read_text())
    return str(compose["services"]["redis"]["image"])


@pytest.fixture(scope="session")
def redis_container(redis_image: str) -> Iterator[RedisContainer]:
    with RedisContainer(redis_image, password="test") as container:
        yield container


@pytest.fixture(scope="session")
def redis_url(redis_container: RedisContainer) -> str:
    host = redis_container.get_container_host_ip()
    port = redis_container.get_exposed_port(redis_container.port)
    return f"redis://:test@{host}:{port}/0"


@pytest_asyncio.fixture
async def make_redis(redis_url: str) -> AsyncIterator[Callable[[], Redis]]:
    """Open extra connections to the test Redis, e.g. to act as a second worker.

    Every connection is closed after the test.
    """
    clients: list[Redis] = []

    def make() -> Redis:
        client = Redis.from_url(redis_url)
        clients.append(client)
        return client

    try:
        yield make
    finally:
        for client in clients:
            await client.aclose()


@pytest_asyncio.fixture
async def redis_client(make_redis: Callable[[], Redis]) -> AsyncIterator[Redis]:
    """A connection to a Redis that is empty at the start of each test."""
    client = make_redis()
    await client.flushdb()
    yield client


@dataclass(frozen=True)
class SecFixtures:
    """Trimmed copies of real SEC responses for one company, plus one hand-made filing.

    The company is whichever one the `submissions_CIK*.json` file names. The submissions
    page is stored under the name the SEC gave it in `filings.files`.
    """

    cik: int
    ticker_map: bytes
    submissions: bytes
    page_name: str
    page: bytes
    company_facts: bytes
    document: bytes

    @property
    def cik10(self) -> str:
        return f"{self.cik:010d}"

    def json(self, body: bytes) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(body)
        return loaded


@pytest.fixture(scope="session")
def sec_fixtures() -> SecFixtures:
    submissions_files = sorted(SEC_FIXTURES.glob("submissions_CIK*.json"))
    assert len(submissions_files) == 1, f"expected one submissions_CIK*.json in {SEC_FIXTURES}"
    submissions_path = submissions_files[0]
    cik = int(submissions_path.stem.removeprefix("submissions_CIK"))
    submissions = submissions_path.read_bytes()
    page_name = json.loads(submissions)["filings"]["files"][0]["name"]
    return SecFixtures(
        cik=cik,
        ticker_map=(SEC_FIXTURES / "company_tickers.json").read_bytes(),
        submissions=submissions,
        page_name=page_name,
        page=(SEC_FIXTURES / page_name).read_bytes(),
        company_facts=(SEC_FIXTURES / f"companyfacts_CIK{cik:010d}.json").read_bytes(),
        document=(SEC_FIXTURES / "sample_filing.htm").read_bytes(),
    )


class FilingDocuments:
    """The 30 compressed filings in tests/fixtures/filings, read back byte for byte.

    `read(id)` decompresses one document and checks its SHA-256 against manifest.json, so a
    corrupted or swapped file fails loudly instead of changing what a parser test sees. Ids look
    like `rtx-10k-2019-02-07`; `entries` has the manifest rows (sector, filer, why, ...) by id.
    """

    def __init__(self, directory: Path = FILINGS_FIXTURES) -> None:
        self._directory = directory
        manifest = json.loads((directory / "manifest.json").read_text())
        self.entries: dict[str, dict[str, Any]] = {row["id"]: row for row in manifest}
        self._cache: dict[str, bytes] = {}

    def read(self, doc_id: str) -> bytes:
        if doc_id not in self._cache:
            entry = self.entries[doc_id]  # KeyError for an unknown id
            try:
                data = lzma.decompress((self._directory / entry["file"]).read_bytes())
            except lzma.LZMAError as exc:
                raise ValueError(f"{doc_id}: the compressed file is corrupt ({exc})") from exc
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError(
                    f"{doc_id}: the document does not match its SHA-256 in the manifest"
                )
            self._cache[doc_id] = data
        return self._cache[doc_id]


@pytest.fixture(scope="session")
def filing_documents() -> FilingDocuments:
    return FilingDocuments()
