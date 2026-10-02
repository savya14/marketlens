import asyncio
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
import yaml
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer

from marketlens.db.session import create_engine

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.yml"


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
