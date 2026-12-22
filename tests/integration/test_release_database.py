"""The database file of a release, on a real database: made, restored, and refused."""

import asyncio
import hashlib
import json
from pathlib import Path

import pytest
from sqlalchemy import make_url, update
from testcontainers.community.postgres import PostgresContainer

from marketlens.core.config import Settings
from marketlens.db.models import Company, JobRun
from marketlens.db.session import create_engine, create_session_factory
from tests.helpers import load_script
from tests.seed_compose import seed_empty

release = load_script("release_database")
restore = load_script("restore_check")

ADDRESS = "someone@marketlens.test"


async def add_failed_job(url: str) -> None:
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            error = f"SecError: 403 for 'MarketLens {ADDRESS}'"
            session.add(JobRun(job_type="x", params={}, status="failed", error=error))
            await session.commit()
    finally:
        await engine.dispose()


async def name_a_company(url: str, name: str) -> None:
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            await session.execute(update(Company).where(Company.ticker == "AAPL").values(name=name))
            await session.commit()
    finally:
        await engine.dispose()


def test_a_release_file_has_all_data_but_the_job_history_and_nothing_private(
    migrated_database_url: str, postgres_container: PostgresContainer, tmp_path: Path
) -> None:
    companies = asyncio.run(seed_empty(migrated_database_url))
    asyncio.run(add_failed_job(migrated_database_url))
    # The password of the test database is the word "test", which is in many filings.
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:not-in-any-filing@localhost/d",
        redis_url="redis://localhost",
        sec_user_agent=f"MarketLens {ADDRESS}",
    )
    name = make_url(migrated_database_url).database
    container = str(postgres_container.get_wrapped_container().id)
    postgres = ("docker", "exec", "-i", "-e", f"POSTGRES_DB={name}", container)
    dump = tmp_path / "marketlens-db.dump"

    release.make(tmp_path, settings, {}, postgres)

    assert sorted(file.name for file in tmp_path.iterdir()) == [
        "marketlens-db.dump",
        "marketlens-db.dump.sha256",
        "marketlens-db.json",
    ]
    digest = hashlib.sha256(dump.read_bytes()).hexdigest()
    assert (tmp_path / "marketlens-db.dump.sha256").read_text() == f"{digest}  {dump.name}\n"
    facts = json.loads((tmp_path / "marketlens-db.json").read_text())
    assert facts["revision"] == release.newest_revision()
    assert facts["rows"]["companies"] == companies
    assert facts["rows"]["job_runs"] == 0

    assert restore.check(dump).startswith("OK: marketlens-db.dump restores. 7 tables")
    facts["rows"]["companies"] += 1
    (tmp_path / "marketlens-db.json").write_text(json.dumps(facts | {"revision": "0001"}))
    with pytest.raises(restore.CheckFailed) as failed:
        restore.check(dump)
    assert str(failed.value).splitlines()[1:] == [
        f"companies: {companies + 1} recorded, {companies} restored",
        f"Alembic revision: 0001 recorded, {release.newest_revision()} restored",
    ]

    asyncio.run(name_a_company(migrated_database_url, f"Apple, says {ADDRESS}"))
    with pytest.raises(release.Refused, match="the contact address for the SEC is in it"):
        release.make(tmp_path, settings, {}, postgres)
    assert list(tmp_path.iterdir()) == []
