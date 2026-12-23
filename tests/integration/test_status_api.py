"""GET /v1/status (spec launch.md 5) on a database of its own, because the tests write its jobs."""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.api.deps import close_clients
from marketlens.api.main import create_app
from marketlens.core.config import Settings, get_settings
from marketlens.core.queue import (
    TASK_DISCOVER_FILINGS,
    TASK_PARSE_SECTIONS,
    TASK_REFRESH_COMPANY_FACTS,
)
from marketlens.db.job_runs import create_job
from marketlens.db.models import Company, Filing
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.xbrl import JOB_COMPANY_FACTS


@pytest_asyncio.fixture
async def session(migrated_database_url: str) -> AsyncIterator[AsyncSession]:
    engine = create_engine(migrated_database_url)
    async with create_session_factory(engine)() as opened:
        yield opened
    await engine.dispose()


@pytest_asyncio.fixture
async def api(
    migrated_database_url: str, redis_url: str, redis_client: Redis
) -> AsyncIterator[httpx.AsyncClient]:
    settings = Settings(
        _env_file=None,
        database_url=migrated_database_url,
        redis_url=redis_url,
        public_rate_limit_per_minute=3,
    )
    await redis_client.flushdb()
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await close_clients()
    await redis_client.flushdb()


async def add_filing(
    session: AsyncSession, number: int, form: str, filed: date, *, in_universe: bool = True
) -> None:
    company = Company(cik=f"{number:010d}", ticker=f"T{number}", in_universe=in_universe)
    session.add(company)
    await session.flush()
    accession = f"{number:010d}-26-000001"
    session.add(
        Filing(
            company_id=company.id,
            accession_no=accession,
            form_type=form,
            filing_date=filed,
            filed_at=datetime.combine(filed, datetime.min.time(), UTC),
            primary_doc_url=f"https://www.sec.gov/Archives/edgar/data/{number}/{accession}/d.htm",
            status="discovered",
        )
    )
    await session.commit()


async def add_job(session: AsyncSession, job_type: str, status: str, ago: timedelta) -> datetime:
    when = datetime.now(UTC) - ago
    job = await create_job(session, job_type, {}, status=status)
    job.created_at = when
    if status != "running":
        job.finished_at = when
    await session.commit()
    return when


async def status_of(api: httpx.AsyncClient) -> dict[str, Any]:
    response = await api.get("/v1/status")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body: dict[str, Any] = response.json()
    return body


async def test_an_empty_database_has_no_dates(api: httpx.AsyncClient) -> None:
    assert await status_of(api) == {"newest_filing": None, "last_update": None, "state": "idle"}


async def test_the_newest_filing_is_one_the_pages_list(
    api: httpx.AsyncClient, session: AsyncSession
) -> None:
    await add_filing(session, 1, "10-Q", date(2026, 12, 17))
    await add_filing(session, 2, "10-K", date(2026, 12, 18))
    await add_filing(session, 3, "8-K", date(2026, 12, 22))  # listed only when asked for
    await add_filing(session, 4, "10-K", date(2026, 12, 23), in_universe=False)

    assert (await status_of(api))["newest_filing"] == "2026-12-18"


async def test_an_update_from_its_start_to_its_end(
    api: httpx.AsyncClient, session: AsyncSession
) -> None:
    await add_job(session, TASK_DISCOVER_FILINGS, "failed", timedelta(hours=3))
    failed = await status_of(api)
    parsed = await add_job(session, TASK_PARSE_SECTIONS, "succeeded", timedelta(minutes=2))
    await add_job(session, TASK_REFRESH_COMPANY_FACTS, "succeeded", timedelta(minutes=1))
    await add_job(session, JOB_COMPANY_FACTS, "running", timedelta(minutes=1))
    updating = await status_of(api)

    assert (failed["last_update"], failed["state"]) == (None, "failed")
    assert datetime.fromisoformat(updating["last_update"]) == parsed
    assert updating["state"] == "updating"  # the figures of one company are still on their way


async def test_it_counts_in_the_rate_limit(api: httpx.AsyncClient) -> None:
    codes = [(await api.get("/v1/status")).status_code for _ in range(4)]

    assert codes == [200, 200, 200, 429]
