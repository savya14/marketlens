"""The companies of the universe and their filings (spec read-api.md 5.2).

    GET /v1/companies                    search, sorted by ticker
    GET /v1/companies/{ticker}           the profile
    GET /v1/companies/{ticker}/filings   the company's filings, newest first

No last close on the profile: prices come after v1.0 (PRD section 8).
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select, tuple_

from marketlens.api.caching import cache_publicly
from marketlens.api.deps import SessionDep
from marketlens.api.lookups import company_by_ticker, is_storable
from marketlens.api.pagination import (
    DEFAULT_LIMIT,
    CursorParam,
    LimitParam,
    decode_cursor,
    split_page,
    ticker_key,
)
from marketlens.api.problems import problem_responses
from marketlens.api.rate_limit import limit_public_reads
from marketlens.api.routers.filings import (
    FilingItem,
    FilingsPage,
    FormType,
    forms_for,
    list_filings,
)
from marketlens.db.models import Company, MetricResolved

LATEST_FILINGS = 5
MAX_QUERY_CHARS = 100

router = APIRouter(
    prefix="/v1/companies",
    tags=["companies"],
    dependencies=[Depends(limit_public_reads), Depends(cache_publicly)],
    responses=problem_responses(
        {422: "A parameter is out of range", 429: "Over the rate limit; see `Retry-After`"}
    ),
)

TickerPath = Annotated[str, Path(description="Ticker, in any case", examples=["AAPL"])]


class CompanyItem(BaseModel):
    """One company in a list."""

    model_config = ConfigDict(from_attributes=True)

    ticker: str = Field(examples=["AAPL"])
    name: str | None = Field(examples=["Apple Inc."])
    cik: str = Field(description="SEC company number, ten digits", examples=["0000320193"])
    sector: str | None = Field(examples=["Technology"])
    industry: str | None = Field(examples=["Consumer electronics"])
    exchange: str | None = Field(examples=["Nasdaq"])


class CompaniesPage(BaseModel):
    companies: list[CompanyItem]
    next_cursor: str | None = Field(description="Pass it as `cursor`; null on the last page")


class CompanyProfile(CompanyItem):
    sic: str | None = Field(description="SEC industry code", examples=["3571"])
    fiscal_year_end: str | None = Field(description="Month and day, MMDD", examples=["0926"])
    latest_filings: list[FilingItem] = Field(description="The five latest 10-K and 10-Q filings")
    fiscal_years: list[int] = Field(
        description="Fiscal years with financial data, newest first", examples=[[2025, 2024]]
    )


@router.get(
    "",
    response_model=CompaniesPage,
    summary="Search companies",
    responses=problem_responses({400: "The cursor is not one this API returned"}),
)
async def list_companies(
    session: SessionDep,
    query: Annotated[
        str,
        Query(
            max_length=MAX_QUERY_CHARS,
            description="Start of a ticker, or any part of a name, in any case",
            examples=["app"],
        ),
    ] = "",
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
) -> CompaniesPage:
    """The companies of the universe, sorted by ticker."""
    statement = select(Company).where(Company.in_universe)
    wanted = query.strip()
    if not is_storable(wanted):
        return CompaniesPage(companies=[], next_cursor=None)
    if wanted:
        # autoescape: a % or _ the user typed is matched as itself, not as a wildcard.
        statement = statement.where(
            or_(
                Company.ticker.istartswith(wanted, autoescape=True),
                Company.name.icontains(wanted, autoescape=True),
            )
        )
    if cursor is not None:
        after = decode_cursor(cursor, ticker_key)
        statement = statement.where(tuple_(Company.ticker, Company.id) > after)
    statement = statement.order_by(Company.ticker, Company.id).limit(limit + 1)
    rows = (await session.scalars(statement)).all()
    page, next_cursor = split_page(rows, limit, lambda company: (company.ticker, company.id))
    return CompaniesPage(
        companies=[CompanyItem.model_validate(company) for company in page],
        next_cursor=next_cursor,
    )


@router.get(
    "/{ticker}",
    response_model=CompanyProfile,
    summary="One company",
    responses=problem_responses({404: "No company in the universe has this ticker"}),
)
async def get_company(ticker: TickerPath, session: SessionDep) -> CompanyProfile:
    """The profile, the latest filings, and the years that the financials endpoint can serve."""
    company = await company_by_ticker(session, ticker)
    latest = await list_filings(session, company_id=company.id, limit=LATEST_FILINGS)
    years = await session.scalars(
        select(MetricResolved.fiscal_year)
        .where(MetricResolved.company_id == company.id)
        .distinct()
        .order_by(MetricResolved.fiscal_year.desc())
    )
    return CompanyProfile(
        **CompanyItem.model_validate(company).model_dump(),
        sic=company.sic,
        fiscal_year_end=company.fiscal_year_end,
        latest_filings=latest.filings,
        fiscal_years=list(years),
    )


@router.get(
    "/{ticker}/filings",
    response_model=FilingsPage,
    summary="One company's filings",
    responses=problem_responses(
        {
            400: "The cursor is not one this API returned",
            404: "No company in the universe has this ticker",
        }
    ),
)
async def company_filings(
    ticker: TickerPath,
    session: SessionDep,
    form: Annotated[
        FormType | None, Query(description="One form; 10-K and 10-Q when omitted")
    ] = None,
    filed_from: Annotated[
        date | None, Query(alias="from", description="Filed on or after this date")
    ] = None,
    filed_to: Annotated[
        date | None, Query(alias="to", description="Filed on or before this date")
    ] = None,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
) -> FilingsPage:
    """The company's filings, newest first. A `from` after `to` matches nothing."""
    company = await company_by_ticker(session, ticker)
    return await list_filings(
        session,
        forms=forms_for(form),
        company_id=company.id,
        filed_from=filed_from,
        filed_to=filed_to,
        cursor=cursor,
        limit=limit,
    )
