from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

import structlog
from fastapi import FastAPI
from pydantic import BaseModel

from marketlens.api import problems
from marketlens.api.routers import admin
from marketlens.core.config import get_settings
from marketlens.core.logging import configure_logging


class HealthResponse(BaseModel):
    status: Literal["ok"]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Settings load here, not at import, so importing this module needs no environment.
    settings = get_settings()
    configure_logging(settings.log_level)
    structlog.get_logger().info("api_started", log_level=settings.log_level)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="MarketLens", lifespan=lifespan)
    problems.install(app)
    app.include_router(admin.router)

    @app.get("/health", response_model=HealthResponse, tags=["ops"])
    async def health() -> HealthResponse:
        """Liveness only: the process is up. Database and Redis are not touched."""
        return HealthResponse(status="ok")

    return app


app = create_app()
