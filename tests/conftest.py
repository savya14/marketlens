import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
import yaml
from sqlalchemy.ext.asyncio import AsyncSession
from testcontainers.community.postgres import PostgresContainer

import marketlens.db.models  # noqa: F401  (registers every model on Base.metadata)
from marketlens.db.base import Base
from marketlens.db.session import create_engine

COMPOSE_FILE = Path(__file__).resolve().parents[1] / "docker-compose.yml"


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


async def _create_schema(url: str) -> None:
    engine = create_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def database_url(postgres_container: PostgresContainer) -> str:
    """URL of a throwaway database with the schema created once per test session.

    Sync on purpose: Alembic's env.py calls asyncio.run, which cannot run inside a running
    event loop, and the schema setup will move to `alembic upgrade head`.
    """
    url = postgres_container.get_connection_url()
    asyncio.run(_create_schema(url))
    return url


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
