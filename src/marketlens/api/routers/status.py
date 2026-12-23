"""How old the data is, and whether it is being updated (spec launch.md 5).

    GET /v1/status

The pages ask for it from the browser, and it is never cached: they themselves are cached for five
minutes, and "updating now" would be old by then.
"""

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from marketlens.api.deps import SessionDep
from marketlens.api.problems import problem_responses
from marketlens.api.rate_limit import limit_public_reads
from marketlens.api.routers.filings import PERIODIC_FORMS
from marketlens.db.models import Company, Filing
from marketlens.ingestion.updates import data_updates

router = APIRouter(
    prefix="/v1/status",
    tags=["status"],
    dependencies=[Depends(limit_public_reads)],
    responses=problem_responses({429: "Over the rate limit; see `Retry-After`"}),
)


class DataStatus(BaseModel):
    newest_filing: date | None = Field(
        description="Filing date of the newest 10-K or 10-Q; null if there is none"
    )
    last_update: datetime | None = Field(
        description="When the last complete update was made; null if there was none here"
    )
    state: Literal["idle", "updating", "failed"] = Field(
        description="`failed`: a step failed after the last complete update"
    )


@router.get("", response_model=DataStatus, summary="How old the data is")
async def get_status(session: SessionDep, response: Response) -> DataStatus:
    """The newest filing, the last update of the data, and whether one is running."""
    response.headers["Cache-Control"] = "no-store"
    newest = await session.scalar(
        select(func.max(Filing.filing_date))
        .join(Company, Company.id == Filing.company_id)
        .where(Company.in_universe, Filing.form_type.in_(PERIODIC_FORMS))
    )
    updates = await data_updates(session, datetime.now(UTC))
    state: Literal["idle", "updating", "failed"] = "idle"
    if updates.job_running:
        state = "updating"
    elif updates.failed:
        state = "failed"
    return DataStatus(newest_filing=newest, last_update=updates.last_update, state=state)
