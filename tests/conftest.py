import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable, Iterator

import httpx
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

from marketlens.api.deps import close_clients
from marketlens.api.main import create_app
from marketlens.core.config import Settings, get_settings
from marketlens.db.session import create_engine
from tests.api_seed import seed_read_api
from tests.helpers import (
    COMPOSE_FILE,
    ROOT,
    SEC_FIXTURES,
    FilingDocuments,
    SecFixtures,
)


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


@pytest.fixture(scope="session")
def read_api_database_url(
    database_url: str,
    make_alembic_config: Callable[[str], Config],
    filing_documents: FilingDocuments,
    sec_fixtures: SecFixtures,
) -> Iterator[str]:
    """URL of one database seeded for the read API (tests/api_seed.py), shared by the session.

    Seeding takes seconds and the public API only reads, so tests share it. Never write to it.
    """
    name = "read_api"
    asyncio.run(_run_autocommit(database_url, f'CREATE DATABASE "{name}"'))
    url = make_url(database_url).set(database=name).render_as_string(hide_password=False)
    command.upgrade(make_alembic_config(url), "head")
    asyncio.run(seed_read_api(url, filing_documents, sec_fixtures))
    yield url
    asyncio.run(_run_autocommit(database_url, f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest_asyncio.fixture
async def read_api(
    read_api_database_url: str, redis_url: str, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    """A client of the app on the seeded database, with a rate limit no test can reach."""
    settings = Settings(
        _env_file=None,
        database_url=read_api_database_url,
        redis_url=redis_url,
        public_rate_limit_per_minute=1_000_000,
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await close_clients()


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


@pytest.fixture(scope="session")
def filing_documents() -> FilingDocuments:
    return FilingDocuments()
