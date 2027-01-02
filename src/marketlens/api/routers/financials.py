"""Resolved metrics of one company, and one metric across companies (spec read-api.md 5.4).

    GET /v1/companies/{ticker}/financials
    GET /v1/financials/compare

Both read `metrics_resolved` through `load_series`. Two rules apply there: a balance-sheet metric
has no stored Q4, so a quarterly series serves the year-end (FY) row as Q4; and every
`shares_outstanding` value says on which date the shares were counted.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path as FilePath
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.api.caching import cache_publicly
from marketlens.api.deps import SessionDep, SettingsDep
from marketlens.api.lookups import companies_by_ticker, company_by_ticker
from marketlens.api.problems import ProblemError, problem_responses
from marketlens.api.rate_limit import limit_public_reads
from marketlens.api.routers.companies import TickerPath
from marketlens.db.models import Company, FinancialFact, MetricResolved
from marketlens.ingestion.metrics import ConceptMap, MetricSpec, load_concept_map

MAX_COMPARED = 5  # FR-4.3
DEFAULT_YEARS = 5
MAX_YEARS = 20
MAX_LIST_CHARS = 1000
SHARES_OUTSTANDING = "shares_outstanding"
QUARTERS = ("Q1", "Q2", "Q3", "Q4")
SEC_FILING_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accession}-index.htm"

Period = Literal["annual", "quarterly"]

router = APIRouter(
    prefix="/v1",
    tags=["financials"],
    dependencies=[Depends(limit_public_reads), Depends(cache_publicly)],
    responses=problem_responses(
        {
            404: "No company in the universe has this ticker",
            422: "A parameter is out of range, or a metric is unknown",
            429: "Over the rate limit; see `Retry-After`",
        }
    ),
)

YearsParam = Annotated[
    int,
    Query(ge=1, le=MAX_YEARS, description="Fiscal years, counted back from the latest with data"),
]


class MetricValue(BaseModel):
    """One value and where it came from."""

    fiscal_year: int = Field(examples=[2025])
    fiscal_period: Literal["Q1", "Q2", "Q3", "Q4", "FY"]
    period_start: date | None = Field(description="Null for a balance-sheet metric")
    period_end: date
    value: str = Field(
        description="Exact decimal, as a string: a JSON number would be rounded to a float",
        examples=["416161000000", "7.46"],
    )
    unit: str = Field(examples=["USD"])
    derivation: Literal["reported", "ytd_difference", "fy_minus_9m", "sum_of_quarters"] = Field(
        description="`reported`, or how a quarter was computed from longer periods, or a year "
        "from its quarters"
    )
    restated: bool = Field(description="A later filing changed the first reported value")
    split_factor: str = Field(
        description="What the filed figure was adjusted by to today's share basis", examples=["1"]
    )
    unit_scale: str = Field(
        description="What a share count was multiplied by because the company filed it in "
        "thousands or in millions",
        examples=["1"],
    )
    mixed_basis: bool = Field(
        description="The company restated only a part of this fiscal year, so its four quarters do "
        "not add up to it"
    )
    source_concept: str = Field(examples=["us-gaap:NetIncomeLoss"])
    source_accession: str = Field(examples=["0000320193-25-000079"])
    source_url: str = Field(description="The source filing on sec.gov; it can be an amendment")
    served_from: Literal["FY"] | None = Field(
        description="`FY` on a Q4 balance that is stored as the year-end balance"
    )
    count_date: date | None = Field(
        description="`shares_outstanding` only: the date on which the shares were counted"
    )


class MetricSeries(BaseModel):
    metric: str = Field(examples=["net_income"])
    label: str
    unit: str
    values: list[MetricValue] = Field(description="Oldest first; empty when there is no data")


class CompanyFinancials(BaseModel):
    ticker: str
    name: str | None
    period: Period
    metrics: list[MetricSeries]


class CompanySeries(BaseModel):
    ticker: str
    name: str | None
    values: list[MetricValue] = Field(description="Oldest first; empty when there is no data")


class Comparison(BaseModel):
    metric: str
    label: str
    unit: str
    period: Period
    series: list[CompanySeries] = Field(description="In the order the tickers were given")


# --------------------------------------------------------------------------------------
# Parameters
# --------------------------------------------------------------------------------------


@lru_cache
def concept_map_at(path: FilePath) -> ConceptMap:
    """The concept map, read once per process: it is part of the image and never changes."""
    return load_concept_map(path)


def get_metric_specs(settings: SettingsDep) -> dict[str, MetricSpec]:
    """The metrics there are, by name, in the order of config/concept_map.yaml."""
    return dict(concept_map_at(settings.concept_map_file).metrics)


SpecsDep = Annotated[dict[str, MetricSpec], Depends(get_metric_specs)]


def split_names(value: str) -> list[str]:
    """A comma-separated parameter as its distinct names, in the order given."""
    return list(dict.fromkeys(name for part in value.split(",") if (name := part.strip())))


def known_metrics(names: Sequence[str], specs: dict[str, MetricSpec]) -> list[str]:
    """The names back, or a 422 that lists the valid ones if any is unknown."""
    unknown = [name for name in names if name not in specs]
    if unknown:
        detail = f"unknown metric {', '.join(map(repr, unknown))}; valid: {', '.join(specs)}"
        raise ProblemError(422, "Unknown metric", detail)
    return list(names)


# --------------------------------------------------------------------------------------
# From a row to a value
# --------------------------------------------------------------------------------------


def decimal_string(value: Decimal) -> str:
    """The exact value without padding zeros: 416161000000.000000 is "416161000000".

    Not `Decimal.normalize`, which rounds to the context's 28 digits and writes 1E+9; the column
    holds 30.
    """
    digits = format(value, "f")
    return digits.rstrip("0").rstrip(".") if "." in digits else digits


def source_url(cik: str, accession: str) -> str:
    """The index page of a filing on sec.gov.

    Built from the numbers, not looked up: the source can be an amendment (10-K/A) or a filing
    from before 2019, and neither is in `filings`.
    """
    folder = accession.replace("-", "")
    return SEC_FILING_URL.format(cik=int(cik), folder=folder, accession=accession)


def to_value(
    metric: MetricResolved, count_date: date | None, cik: str, period: Period
) -> MetricValue:
    """One `metrics_resolved` row as the API serves it (spec 5.4)."""
    year_end_as_q4 = period == "quarterly" and metric.fiscal_period == "FY"
    return MetricValue.model_validate(
        {
            "fiscal_year": metric.fiscal_year,
            "fiscal_period": "Q4" if year_end_as_q4 else metric.fiscal_period,
            "period_start": metric.period_start,
            "period_end": metric.period_end,
            "value": decimal_string(metric.value),
            "unit": metric.unit,
            "derivation": metric.derivation,
            "restated": metric.restated,
            "split_factor": decimal_string(metric.split_factor),
            "unit_scale": decimal_string(metric.unit_scale),
            "mixed_basis": metric.mixed_basis,
            "source_concept": metric.source_concept,
            "source_accession": metric.source_accession,
            "source_url": source_url(cik, metric.source_accession),
            "served_from": "FY" if year_end_as_q4 else None,
            "count_date": count_date,
        }
    )


async def load_series(
    session: AsyncSession,
    companies: Sequence[Company],
    metrics: Sequence[str],
    period: Period,
    years: int,
) -> dict[tuple[int, str], list[MetricValue]]:
    """The values of each (company id, metric), oldest first.

    `years` counts back from each company's own latest fiscal year with data for these metrics
    and this period, so a company that has not filed this year yet still has `years` of them.
    """
    if period == "annual":
        in_period = MetricResolved.fiscal_period == "FY"
    else:
        # A balance has no period_start, and at the year end only an FY row (xbrl-facts.md 3.2).
        in_period = or_(
            MetricResolved.fiscal_period.in_(QUARTERS),
            and_(MetricResolved.fiscal_period == "FY", MetricResolved.period_start.is_(None)),
        )
    wanted = and_(
        MetricResolved.company_id.in_([company.id for company in companies]),
        MetricResolved.metric.in_(metrics),
        in_period,
    )
    latest = (
        select(MetricResolved.company_id, func.max(MetricResolved.fiscal_year).label("year"))
        .where(wanted)
        .group_by(MetricResolved.company_id)
        .subquery()
    )
    # A cover-page share count is taken weeks after the period ends; its date is on the fact.
    counted = and_(
        MetricResolved.metric == SHARES_OUTSTANDING,
        FinancialFact.id == MetricResolved.source_fact_ids[1],  # SQL arrays count from 1
    )
    rows = await session.execute(
        select(MetricResolved, FinancialFact.period_end.label("count_date"))
        .join(latest, latest.c.company_id == MetricResolved.company_id)
        .outerjoin(FinancialFact, counted)
        .where(wanted, MetricResolved.fiscal_year > latest.c.year - years)
    )
    ciks = {company.id: company.cik for company in companies}
    series: defaultdict[tuple[int, str], list[MetricValue]] = defaultdict(list)
    for metric, count_date in rows:
        value = to_value(metric, count_date, ciks[metric.company_id], period)
        series[metric.company_id, metric.metric].append(value)
    for values in series.values():
        values.sort(key=lambda v: (v.fiscal_year, v.fiscal_period))
    return series


# --------------------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------------------


@router.get(
    "/companies/{ticker}/financials",
    response_model=CompanyFinancials,
    summary="One company's financials",
)
async def company_financials(
    ticker: TickerPath,
    session: SessionDep,
    specs: SpecsDep,
    metrics: Annotated[
        str,
        Query(
            max_length=MAX_LIST_CHARS,
            description="Metric names, separated by commas; all of them when omitted",
            examples=["revenue,net_income"],
        ),
    ] = "",
    period: Period = "annual",
    years: YearsParam = DEFAULT_YEARS,
) -> CompanyFinancials:
    """Each metric as a series of fiscal years or quarters, every value with its source filing.

    In the quarterly series the year-end balance is served as Q4 (`served_from` is `FY`).
    """
    names = known_metrics(split_names(metrics), specs) or list(specs)
    company = await company_by_ticker(session, ticker)
    series = await load_series(session, [company], names, period, years)
    return CompanyFinancials(
        ticker=company.ticker,
        name=company.name,
        period=period,
        metrics=[
            MetricSeries(
                metric=name,
                label=specs[name].label,
                unit=specs[name].unit,
                values=series.get((company.id, name), []),
            )
            for name in names
        ],
    )


@router.get("/financials/compare", response_model=Comparison, summary="One metric across companies")
async def compare(
    session: SessionDep,
    specs: SpecsDep,
    tickers: Annotated[
        str,
        Query(
            max_length=MAX_LIST_CHARS,
            description=f"1 to {MAX_COMPARED} tickers, separated by commas",
            examples=["AAPL,NVDA"],
        ),
    ],
    metric: Annotated[
        str, Query(max_length=MAX_LIST_CHARS, description="Metric name", examples=["revenue"])
    ],
    period: Period = "annual",
    years: YearsParam = DEFAULT_YEARS,
) -> Comparison:
    """The same metric for up to five companies; one without data has an empty series."""
    wanted = list(dict.fromkeys(name.upper() for name in split_names(tickers)))
    if not 1 <= len(wanted) <= MAX_COMPARED:
        raise ProblemError(
            422, "Invalid request", f"give 1 to {MAX_COMPARED} tickers, got {len(wanted)}"
        )
    (name,) = known_metrics([metric.strip()], specs)
    companies = await companies_by_ticker(session, wanted)
    series = await load_series(session, companies, [name], period, years)
    return Comparison(
        metric=name,
        label=specs[name].label,
        unit=specs[name].unit,
        period=period,
        series=[
            CompanySeries(
                ticker=company.ticker,
                name=company.name,
                values=series.get((company.id, name), []),
            )
            for company in companies
        ],
    )
