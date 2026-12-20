import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
import structlog

from marketlens.api.deps import close_clients, engine_for, redis_for
from marketlens.api.main import create_app
from marketlens.core.config import get_settings

ENV_NAMES = ("DATABASE_URL", "REDIS_URL", "LOG_LEVEL", "UNIVERSE_FILE")


@pytest.fixture(autouse=True)
def clean_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    # ASGITransport does not run the lifespan, so these requests need no Settings.
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


def set_settings_env(monkeypatch: pytest.MonkeyPatch, log_level: str) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5432/db")
    monkeypatch.setenv("REDIS_URL", "redis://:p@localhost:6379/0")
    monkeypatch.setenv("LOG_LEVEL", log_level)


def read_events(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


async def test_health_returns_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_needs_no_settings_database_or_redis(client: httpx.AsyncClient) -> None:
    # clean_state removed every setting; liveness must not depend on any of them.
    response = await client.get("/health")

    assert response.status_code == 200


async def test_health_is_documented_in_the_openapi_schema(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    operation = schema["paths"]["/health"]["get"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/HealthResponse"
    }


async def test_startup_logs_json_at_the_configured_level(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_settings_env(monkeypatch, "INFO")
    app = create_app()

    async with app.router.lifespan_context(app):
        pass

    (event,) = read_events(capsys)
    assert event["event"] == "api_started"
    assert event["log_level"] == "INFO"


async def test_startup_applies_the_settings_log_level(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_settings_env(monkeypatch, "WARNING")
    app = create_app()

    async with app.router.lifespan_context(app):
        structlog.get_logger().info("hidden")
        structlog.get_logger().warning("shown")

    assert [e["event"] for e in read_events(capsys)] == ["shown"]


async def test_shutdown_closes_the_shared_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    set_settings_env(monkeypatch, "ERROR")
    app = create_app()

    async with app.router.lifespan_context(app):
        engine, redis = engine_for(get_settings()), redis_for(get_settings())
        assert engine_for(get_settings()) is engine

    assert engine_for(get_settings()) is not engine and redis_for(get_settings()) is not redis
    await close_clients()
