import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, Literal

import structlog
from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import text

from marketlens.api import problems
from marketlens.api.deps import SettingsDep, close_clients, engine_for, redis_for
from marketlens.api.problems import ProblemError, problem_responses
from marketlens.api.routers import admin, companies, filings, financials, status
from marketlens.core.config import Settings, get_settings
from marketlens.core.logging import configure_logging

READY_TIMEOUT_SECONDS = 2.0  # per check; the deploy step polls, so a slow answer is a "no"
OPENAPI_TAGS = [
    {"name": "companies", "description": "The companies of the universe"},
    {"name": "filings", "description": "10-K, 10-Q and 8-K filings, and the text of their Items"},
    {"name": "financials", "description": "Metrics resolved from XBRL facts, with their sources"},
    {"name": "status", "description": "How old the data is"},
    {"name": "ops", "description": "Health checks"},
    {"name": "admin", "description": "Ingestion jobs; needs the admin token"},
]
log = structlog.get_logger()


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyChecks(BaseModel):
    postgres: Literal["ok"]
    redis: Literal["ok"]


class ReadyResponse(BaseModel):
    status: Literal["ready"]
    checks: ReadyChecks


async def check_postgres(settings: Settings) -> None:
    async with engine_for(settings).connect() as connection:
        await connection.execute(text("select 1"))


async def check_redis(settings: Settings) -> None:
    await redis_for(settings).ping()


async def failed_checks(settings: Settings) -> list[str]:
    """The names of the dependencies that do not answer in time, checked at the same time."""
    checks: dict[str, Callable[[Settings], Awaitable[None]]] = {
        "postgres": check_postgres,
        "redis": check_redis,
    }

    async def passes(name: str) -> bool:
        try:
            async with asyncio.timeout(READY_TIMEOUT_SECONDS):
                await checks[name](settings)
        except Exception as exc:  # whatever the reason, the dependency cannot be used
            log.warning("ready_check_failed", check=name, error=type(exc).__name__)
            return False
        return True

    results = await asyncio.gather(*(passes(name) for name in checks))
    return [name for name, passed in zip(checks, results, strict=True) if not passed]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Settings load here, not at import, so importing this module needs no environment.
    settings = get_settings()
    configure_logging(settings.log_level)
    log.info("api_started", log_level=settings.log_level)
    yield
    await close_clients()


class MarketLensAPI(FastAPI):
    """FastAPI, with the error body of this API in the schema it generates."""

    def openapi(self) -> dict[str, Any]:
        if self.openapi_schema is None:
            schema = super().openapi()
            problems.add_problem_schema(schema)
            self.openapi_schema = schema
        return self.openapi_schema


def create_app() -> FastAPI:
    app = MarketLensAPI(
        title="MarketLens",
        summary="SEC filings and financials of 50 US companies",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    problems.install(app)
    for module in (companies, filings, financials, status, admin):
        app.include_router(module.router)

    @app.get(
        "/health", response_model=HealthResponse, tags=["ops"], summary="Is the process running"
    )
    async def health() -> HealthResponse:
        """Liveness only: the process is up. Database and Redis are not touched."""
        return HealthResponse(status="ok")

    @app.get(
        "/ready",
        response_model=ReadyResponse,
        tags=["ops"],
        summary="Can the process serve requests",
        responses=problem_responses(
            {503: "Postgres or Redis does not answer; `failed` says which"}
        ),
    )
    async def ready(settings: SettingsDep) -> ReadyResponse:
        """Readiness: Postgres answers `SELECT 1` and Redis answers `PING`. Deploys poll this."""
        failed = await failed_checks(settings)
        if failed:
            detail = f"not answering: {', '.join(failed)}"
            raise ProblemError(503, "Not ready", detail, extra={"failed": failed})
        return ReadyResponse(status="ready", checks=ReadyChecks(postgres="ok", redis="ok"))

    return app


app = create_app()
