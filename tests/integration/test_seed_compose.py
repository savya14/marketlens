"""The seed of the web smoke test: it fills an empty database and leaves any other alone."""

import pytest

from tests.api_seed import OUTSIDER, UNIVERSE
from tests.seed_compose import count_companies, seed_empty


async def test_it_seeds_an_empty_database_once(migrated_database_url: str) -> None:
    companies = len([*UNIVERSE, OUTSIDER])

    assert await seed_empty(migrated_database_url) == companies

    with pytest.raises(RuntimeError, match=f"already has {companies} companies"):
        await seed_empty(migrated_database_url)
    assert await count_companies(migrated_database_url) == companies
