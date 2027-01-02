"""Financials and compare (spec read-api.md 5.4) on the seeded database: real reported figures."""

import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from marketlens.api.routers.financials import (
    concept_map_at,
    decimal_string,
    source_url,
    split_names,
)
from marketlens.db.session import create_engine
from tests.helpers import ROOT

METRICS = list(concept_map_at(ROOT / "config" / "concept_map.yaml").metrics)
Series = Callable[..., Any]


async def get(client: httpx.AsyncClient, path: str, **params: Any) -> Any:
    response = await client.get(path, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "public, max-age=300"
    return response.json()


async def values(
    client: httpx.AsyncClient, ticker: str, metric: str, **params: Any
) -> list[dict[str, Any]]:
    body = await get(client, f"/v1/companies/{ticker}/financials", metrics=metric, **params)
    (series,) = body["metrics"]
    assert series["metric"] == metric
    found: list[dict[str, Any]] = series["values"]
    return found


def periods(series: list[dict[str, Any]]) -> list[tuple[int, str]]:
    return [(v["fiscal_year"], v["fiscal_period"]) for v in series]


# --------------------------------------------------------------------------------------
# The shape of a value
# --------------------------------------------------------------------------------------


async def test_a_value_is_exact_and_carries_its_source(read_api: httpx.AsyncClient) -> None:
    latest = (await values(read_api, "AAPL", "revenue"))[-1]

    accession = latest["source_accession"]
    assert latest == {
        "fiscal_year": 2025,
        "fiscal_period": "FY",
        "period_start": "2024-09-29",
        "period_end": "2025-09-27",
        "value": "416161000000",
        "unit": "USD",
        "derivation": "reported",
        "restated": False,
        "split_factor": "1",
        "unit_scale": "1",
        "mixed_basis": False,
        "source_concept": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
        "source_accession": accession,
        "source_url": (
            "https://www.sec.gov/Archives/edgar/data/320193/"
            f"{accession.replace('-', '')}/{accession}-index.htm"
        ),
        "served_from": None,
        "count_date": None,
    }


async def test_every_stored_value_is_served_exactly(
    read_api: httpx.AsyncClient, read_api_database_url: str
) -> None:
    body = await get(read_api, "/v1/companies/NVDA/financials", years=20)
    quarters = await get(read_api, "/v1/companies/NVDA/financials", years=20, period="quarterly")
    served = {
        (m["metric"], v["fiscal_year"], v["served_from"] or v["fiscal_period"]): Decimal(v["value"])
        for answer in (body, quarters)
        for m in answer["metrics"]
        for v in m["values"]
    }
    engine = create_engine(read_api_database_url)
    async with engine.connect() as connection:
        stored = await connection.execute(
            text(
                "select metric, fiscal_year, fiscal_period, value from metrics_resolved m"
                " join companies c on c.id = m.company_id where c.ticker = 'NVDA'"
            )
        )
        expected = {(m, y, p): v for m, y, p, v in stored}
    await engine.dispose()

    assert served == expected and len(expected) > 300


def test_a_decimal_is_written_in_full_without_padding() -> None:
    assert decimal_string(Decimal("416161000000.000000")) == "416161000000"
    assert decimal_string(Decimal("7.460000")) == "7.46"
    assert decimal_string(Decimal("-0.320000")) == "-0.32"
    assert decimal_string(Decimal("0.000000")) == "0"
    assert decimal_string(Decimal("1E+9")) == "1000000000"
    assert decimal_string(Decimal("100")) == "100"
    widest = "123456789012345678901234.123456"  # all 30 digits of numeric(30,6)
    assert decimal_string(Decimal(widest)) == widest


def test_a_source_link_is_built_from_the_cik_and_the_accession() -> None:
    assert source_url("0000320193", "0000320193-25-000079") == (
        "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/"
        "0000320193-25-000079-index.htm"
    )


# --------------------------------------------------------------------------------------
# Periods and years
# --------------------------------------------------------------------------------------


async def test_annual_is_the_default_and_goes_back_five_years(read_api: httpx.AsyncClient) -> None:
    assert periods(await values(read_api, "AAPL", "net_income")) == [
        (year, "FY") for year in range(2021, 2026)
    ]
    assert periods(await values(read_api, "AAPL", "net_income", years=1)) == [(2025, "FY")]


async def test_a_flow_metric_has_four_real_quarters(read_api: httpx.AsyncClient) -> None:
    quarters = await values(read_api, "AAPL", "revenue", period="quarterly", years=20)
    annual = await values(read_api, "AAPL", "revenue", years=20)

    year = [v for v in quarters if v["fiscal_year"] == 2025]
    assert periods(year) == [(2025, q) for q in ("Q1", "Q2", "Q3", "Q4")]
    assert year[-1]["derivation"] == "fy_minus_9m" and year[-1]["served_from"] is None
    assert year[-1]["value"] == "102466000000"
    assert sum(Decimal(v["value"]) for v in year) == Decimal(annual[-1]["value"])
    assert periods(quarters) == sorted(periods(quarters))


async def test_a_year_end_balance_is_served_as_the_fourth_quarter(
    read_api: httpx.AsyncClient,
) -> None:
    """STATUS, "Requirements the API must meet": a balance has no stored Q4, only an FY row."""
    quarters = await values(read_api, "AAPL", "total_assets", period="quarterly", years=20)
    annual = await values(read_api, "AAPL", "total_assets", years=20)

    q4 = [v for v in quarters if v["fiscal_period"] == "Q4"]
    assert q4[-1]["fiscal_year"] == 2025 and len(q4) >= 6
    assert all(v["served_from"] == "FY" and v["period_start"] is None for v in q4)
    assert [{**v, "fiscal_period": "FY", "served_from": None} for v in q4] == annual
    assert {v["served_from"] for v in quarters if v["fiscal_period"] != "Q4"} == {None}
    assert "FY" not in {v["fiscal_period"] for v in quarters}


async def test_every_share_count_says_when_the_shares_were_counted(
    read_api: httpx.AsyncClient, read_api_database_url: str
) -> None:
    """STATUS, "Requirements the API must meet": `count_date` is the date of the source fact."""
    for ticker in ("AAPL", "COST", "DE", "GOOGL", "NVDA"):
        for period in ("annual", "quarterly"):
            series = await values(read_api, ticker, "shares_outstanding", period=period, years=20)
            assert series and all(v["count_date"] for v in series), (ticker, period)

    latest = (await values(read_api, "AAPL", "shares_outstanding"))[-1]
    engine = create_engine(read_api_database_url)
    async with engine.connect() as connection:
        fact = await connection.execute(
            text(
                "select f.period_end::text from financial_facts f join metrics_resolved m"
                " on f.id = m.source_fact_ids[1] join companies c on c.id = m.company_id"
                " where c.ticker = 'AAPL' and m.metric = 'shares_outstanding'"
                " and m.fiscal_year = :year and m.fiscal_period = 'FY'"
            ),
            {"year": latest["fiscal_year"]},
        )
        assert latest["count_date"] == fact.scalar_one()
    await engine.dispose()


async def test_years_count_back_from_the_latest_year_that_has_this_data(
    read_api: httpx.AsyncClient,
) -> None:
    for ticker in ("AAPL", "COST", "NVDA"):
        everything = await values(read_api, ticker, "revenue", period="quarterly", years=20)
        two = await values(read_api, ticker, "revenue", period="quarterly", years=2)
        last = everything[-1]["fiscal_year"]

        assert two == [v for v in everything if v["fiscal_year"] > last - 2]


# --------------------------------------------------------------------------------------
# Which metrics
# --------------------------------------------------------------------------------------


async def test_all_metrics_come_in_the_order_of_the_concept_map(
    read_api: httpx.AsyncClient,
) -> None:
    for params in ({}, {"metrics": ""}, {"metrics": " , "}):
        body = await get(read_api, "/v1/companies/aapl/financials", **params)

        assert [m["metric"] for m in body["metrics"]] == METRICS and len(METRICS) == 18
        assert body["ticker"] == "AAPL" and body["period"] == "annual"
        assert all(m["label"] and m["unit"] for m in body["metrics"])


async def test_chosen_metrics_keep_their_order_once_each(read_api: httpx.AsyncClient) -> None:
    body = await get(
        read_api, "/v1/companies/AAPL/financials", metrics="revenue, eps_diluted,revenue"
    )

    assert [m["metric"] for m in body["metrics"]] == ["revenue", "eps_diluted"]
    assert re.fullmatch(r"\d\.\d{2}", body["metrics"][1]["values"][-1]["value"])


async def test_a_company_without_facts_has_empty_series(read_api: httpx.AsyncClient) -> None:
    body = await get(read_api, "/v1/companies/RTX/financials", metrics="revenue")

    assert body["metrics"][0]["values"] == []


async def test_an_unknown_metric_is_a_422_that_lists_the_valid_ones(
    read_api: httpx.AsyncClient,
) -> None:
    for path, params in (
        ("/v1/companies/AAPL/financials", {"metrics": "revenue,ebitda"}),
        ("/v1/financials/compare", {"tickers": "AAPL", "metric": "ebitda"}),
        ("/v1/financials/compare", {"tickers": "AAPL", "metric": ""}),
    ):
        response = await read_api.get(path, params=params)

        assert response.status_code == 422
        assert response.headers["content-type"] == "application/problem+json"
        detail = response.json()["detail"]
        assert all(name in detail for name in METRICS)


@pytest.mark.parametrize("params", [{"years": 0}, {"years": 21}, {"period": "monthly"}])
async def test_years_and_period_are_checked(
    read_api: httpx.AsyncClient, params: dict[str, Any]
) -> None:
    for path, needed in (
        ("/v1/companies/AAPL/financials", {}),
        ("/v1/financials/compare", {"tickers": "AAPL", "metric": "revenue"}),
    ):
        assert (await read_api.get(path, params={**needed, **params})).status_code == 422


# --------------------------------------------------------------------------------------
# Compare
# --------------------------------------------------------------------------------------


async def test_compare_gives_each_company_the_series_its_own_page_has(
    read_api: httpx.AsyncClient,
) -> None:
    body = await get(
        read_api, "/v1/financials/compare", tickers="nvda,AAPL,RTX", metric="net_income", years=3
    )

    assert (body["metric"], body["unit"], body["period"]) == ("net_income", "USD", "annual")
    assert [s["ticker"] for s in body["series"]] == ["NVDA", "AAPL", "RTX"]
    for series in body["series"][:2]:
        assert len(series["values"]) == 3
        assert series["values"] == await values(read_api, series["ticker"], "net_income", years=3)
    assert body["series"][2]["values"] == []  # no data is not an error


async def test_compare_takes_one_to_five_tickers(read_api: httpx.AsyncClient) -> None:
    async def ask(tickers: str) -> httpx.Response:
        return await read_api.get(
            "/v1/financials/compare", params={"tickers": tickers, "metric": "revenue"}
        )

    assert (await ask("AAPL,COST,DE,GOOGL,NVDA")).status_code == 200
    assert (await ask("AAPL,aapl, AAPL")).json()["series"][0]["ticker"] == "AAPL"
    for tickers, got in (("AAPL,COST,DE,GOOGL,NVDA,RTX", "got 6"), ("", "got 0"), (",", "got 0")):
        refused = await ask(tickers)
        assert refused.status_code == 422 and got in refused.json()["detail"]
    unknown = await ask("AAPL,ZZZZ,VZ")
    assert unknown.status_code == 404
    assert "'ZZZZ', 'VZ'" in unknown.json()["detail"] and "AAPL" not in unknown.json()["detail"]


def test_names_are_split_once_each_in_order() -> None:
    assert split_names("b, a,,b ,c") == ["b", "a", "c"] and split_names(" , ") == []


def test_the_concept_map_is_read_once() -> None:
    path = Path(ROOT / "config" / "concept_map.yaml")

    assert concept_map_at(path) is concept_map_at(path)
