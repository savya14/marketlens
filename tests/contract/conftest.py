"""The app as it runs in production, for Schemathesis: real settings, real lifespan, seeded data."""

from collections.abc import Iterator

import pytest
import schemathesis
import structlog
from schemathesis.python.asgi import shutdown_lifespans
from schemathesis.schemas import BaseSchema

from marketlens.api.main import create_app
from marketlens.core.config import get_settings


@pytest.fixture(scope="module")  # not session: its environment must not reach other tests
def api_schema(read_api_database_url: str, redis_url: str) -> Iterator[BaseSchema]:
    """The schema of a started app. Schemathesis runs the lifespan and every call on one event
    loop of its own, so the shared engine keeps its connections from one call to the next."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", read_api_database_url)
        patch.setenv("REDIS_URL", redis_url)
        patch.setenv("LOG_LEVEL", "ERROR")
        patch.setenv("PUBLIC_RATE_LIMIT_PER_MINUTE", "1000000")
        get_settings.cache_clear()
        yield schemathesis.openapi.from_asgi("/openapi.json", create_app())
        shutdown_lifespans()  # closes the engine and the Redis client
    get_settings.cache_clear()
    structlog.reset_defaults()
