import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import marketlens.db.models  # noqa: F401  (registers every model on Base.metadata)
from marketlens.core.config import get_settings
from marketlens.db.base import Base

config = context.config

# Tests set attributes["configure_logger"] = False so Alembic does not reconfigure (and
# disable) the loggers of the process that runs it.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# One place for the comparison options. `alembic revision --autogenerate`, `alembic check` and
# the drift test (which calls alembic's check command) all go through here.
COMPARE_OPTIONS = {"compare_type": True, "compare_server_default": True}


def get_url() -> str:
    # config.attributes lets tests point at a container without touching Settings (which also
    # requires REDIS_URL); the CLI and `make migrate` fall through to DATABASE_URL.
    url: str | None = config.attributes.get("database_url")
    return url or str(get_settings().database_url)


def run_migrations_offline() -> None:
    """Emit SQL to the script output without connecting to a database."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **COMPARE_OPTIONS,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, **COMPARE_OPTIONS)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = create_async_engine(get_url(), poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
