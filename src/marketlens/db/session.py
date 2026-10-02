from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# db sits at the bottom of the dependency order and imports nothing from marketlens.core, so the
# URL is passed in. The API layer builds the engine from Settings.


def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: attribute access after commit must not trigger a lazy load,
    # which raises under async. Sessions never commit on their own; callers commit explicitly.
    return async_sessionmaker(engine, expire_on_commit=False)
