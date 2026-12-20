"""Fill the database of a fresh Compose stack with the read API's test data (tests/api_seed.py).

For the `web` CI job, whose smoke test needs companies without asking the SEC. Run it after
`make migrate`:

    uv run python -m tests.seed_compose

It refuses a database that already has companies, so it cannot touch a real one.
"""

import asyncio
import sys

from sqlalchemy import func, select

from marketlens.core.config import get_settings
from marketlens.db.models import Company
from marketlens.db.session import create_engine, create_session_factory
from tests.api_seed import seed_read_api
from tests.helpers import FilingDocuments, load_sec_fixtures


async def count_companies(url: str) -> int:
    engine = create_engine(url)
    try:
        async with create_session_factory(engine)() as session:
            return await session.scalar(select(func.count()).select_from(Company)) or 0
    finally:
        await engine.dispose()


async def seed_empty(url: str) -> int:
    """Seed the database and return how many companies it has now; refuse one that has any."""
    existing = await count_companies(url)
    if existing:
        raise RuntimeError(f"the database already has {existing} companies; nothing was changed")
    await seed_read_api(url, FilingDocuments(), load_sec_fixtures())
    return await count_companies(url)


if __name__ == "__main__":
    try:
        companies = asyncio.run(seed_empty(str(get_settings().database_url)))
    except RuntimeError as exc:
        sys.exit(str(exc))
    sys.stdout.write(f"seeded {companies} companies\n")
