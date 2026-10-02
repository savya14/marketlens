from sqlalchemy import delete, text

from marketlens.db.models import Company
from marketlens.db.session import create_engine, create_session_factory


async def test_engine_connects(database_url: str) -> None:
    engine = create_engine(database_url)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("select 1"))
            assert result.scalar_one() == 1
    finally:
        await engine.dispose()


async def test_committed_objects_stay_readable_without_a_reload(database_url: str) -> None:
    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            company = Company(cik="0000000001", ticker="SESS")
            session.add(company)
            await session.commit()

            # With expire_on_commit=True this access would try a lazy load and raise
            # MissingGreenlet under async.
            assert company.ticker == "SESS"
            assert isinstance(company.id, int)
    finally:
        async with factory() as cleanup:
            await cleanup.execute(delete(Company).where(Company.ticker == "SESS"))
            await cleanup.commit()
        await engine.dispose()


async def test_uncommitted_work_is_rolled_back_when_the_session_closes(database_url: str) -> None:
    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            session.add(Company(cik="0000000002", ticker="ROLL"))
            await session.flush()

        async with factory() as check:
            found = await check.scalar(text("select count(*) from companies where ticker='ROLL'"))
            assert found == 0
    finally:
        await engine.dispose()
