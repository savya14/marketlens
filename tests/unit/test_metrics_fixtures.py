"""The metric resolver on real company facts (spec xbrl-facts.md 9.2): five trimmed payloads.

The fixtures hold facts only, so the fiscal calendar is rebuilt from them the way the facts
fallback does (7.4): the filing's most common (fy, fp), validated, then repaired for untagged
10-Qs. Expected values are the companies' reported figures.
"""

from datetime import date
from decimal import Decimal
from functools import cache

import pytest

from marketlens.ingestion.fiscal import (
    FiscalLabel,
    LabelledFiling,
    label_from_facts,
    repair_quarter_labels,
)
from marketlens.ingestion.metrics import (
    FilingRow,
    IdentifiedFact,
    ResolvedRow,
    ResolveResult,
    build_calendar,
    load_concept_map,
    load_splits,
    resolve_company,
)
from marketlens.ingestion.xbrl import flatten_company_facts
from tests.helpers import ROOT, load_facts_fixture

CONCEPT_MAP = load_concept_map(ROOT / "config" / "concept_map.yaml")
SPLITS = load_splits(ROOT / "config" / "splits.yaml")


def filing_rows(facts: list[IdentifiedFact]) -> list[FilingRow]:
    by_accession: dict[str, list[IdentifiedFact]] = {}
    for stored in facts:
        by_accession.setdefault(stored.fact.accession_no, []).append(stored)
    rows = []
    for accession, group in by_accession.items():
        form = group[0].fact.form
        gaap = [s.fact.period_end for s in group if s.fact.taxonomy == "us-gaap"]
        if form not in ("10-K", "10-Q") or not gaap:
            continue
        end = max(gaap)
        label, _ = label_from_facts(
            form, end, [(s.fact.filing_fy, s.fact.filing_fp) for s in group]
        )
        filed = min(s.fact.filed_on for s in group)
        rows.append(
            FilingRow(
                accession,
                form,
                filed,
                end,
                label.fiscal_year if label else None,
                label.fiscal_period if label else None,
            )
        )
    labelled = [
        LabelledFiling(
            r.accession_no,
            r.form_type,
            r.period_of_report,
            FiscalLabel(r.fiscal_year, r.fiscal_period)
            if r.fiscal_year and r.fiscal_period
            else None,
        )
        for r in rows
    ]
    fixed = repair_quarter_labels(labelled)
    return [
        r._replace(
            fiscal_year=fixed[r.accession_no].fiscal_year,
            fiscal_period=fixed[r.accession_no].fiscal_period,
        )
        if r.accession_no in fixed
        else r
        for r in rows
    ]


@cache
def resolved(ticker: str, split_table: bool = True) -> ResolveResult:
    payload = load_facts_fixture(ticker)
    flat = flatten_company_facts(payload, ended_on_or_after=date(2017, 1, 1)).facts
    facts = [IdentifiedFact(i, f) for i, f in enumerate(flat, start=1)]
    calendar = build_calendar(filing_rows(facts), facts)
    return resolve_company(ticker, facts, calendar, CONCEPT_MAP, SPLITS if split_table else None)


def row(ticker: str, metric: str, year: int, period: str, split_table: bool = True) -> ResolvedRow:
    found = [
        r
        for r in resolved(ticker, split_table).rows
        if (r.metric, r.fiscal_year, r.fiscal_period) == (metric, year, period)
    ]
    assert len(found) == 1, f"{ticker} {metric} {year}{period}: {len(found)} rows"
    return found[0]


def test_apple_fiscal_2025_fourth_quarter_is_the_year_minus_nine_months() -> None:
    q4 = row("AAPL", "revenue", 2025, "Q4")

    assert row("AAPL", "revenue", 2025, "FY").value == Decimal(416_161_000_000)
    assert q4.value == Decimal(102_466_000_000) and q4.derivation == "fy_minus_9m"
    assert q4.period_end == date(2025, 9, 27) and q4.period_start == date(2025, 6, 29)
    assert q4.source_concept == "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"
    assert len(q4.source_fact_ids) == 2


def test_apple_reported_a_discrete_fourth_quarter_in_its_older_10ks() -> None:
    q4 = row("AAPL", "revenue", 2018, "Q4")

    assert q4.value == Decimal(62_900_000_000) and q4.derivation == "reported"


def test_apples_revenue_switches_concept_without_a_gap() -> None:
    assert row("AAPL", "revenue", 2018, "FY").source_concept == "us-gaap:Revenues"
    assert row("AAPL", "revenue", 2019, "FY").source_concept.endswith(
        "RevenueFromContractWithCustomerExcludingAssessedTax"
    )
    years = {
        r.fiscal_year
        for r in resolved("AAPL").rows
        if r.metric == "revenue" and r.fiscal_period == "FY"
    }
    assert set(range(2018, 2026)) <= years


def test_apples_cash_flow_is_year_to_date_so_the_second_quarter_is_a_difference() -> None:
    q2 = row("AAPL", "operating_cash_flow", 2023, "Q2")

    assert q2.value == Decimal(28_560_000_000) and q2.derivation == "ytd_difference"
    assert row("AAPL", "operating_cash_flow", 2023, "Q1").derivation == "reported"


def test_earnings_per_share_has_no_fourth_quarter_where_the_10k_gives_none() -> None:
    assert row("AAPL", "eps_diluted", 2025, "FY").value == Decimal("7.46")
    assert not [
        r
        for r in resolved("AAPL").rows
        if r.metric in ("eps_diluted", "diluted_shares")
        and r.fiscal_period == "Q4"
        and r.fiscal_year >= 2021
    ]


def test_costcos_16_week_fourth_quarter_is_found_by_its_dates() -> None:
    q4 = row("COST", "revenue", 2020, "Q4")

    assert q4.derivation == "reported" and q4.value == Decimal(53_383_000_000)
    assert (q4.period_start, q4.period_end) == (date(2020, 5, 11), date(2020, 8, 30))
    assert q4.period_start is not None and (q4.period_end - q4.period_start).days + 1 == 112


def test_costco_has_no_research_and_development_line() -> None:
    assert "rnd_expense" in resolved("COST").no_series
    assert row("COST", "revenue", 2025, "Q4").derivation == "fy_minus_9m"


def test_nvidias_untagged_2020_quarters_are_filed_under_fiscal_2021() -> None:
    q1 = row("NVDA", "revenue", 2021, "Q1")
    q2 = row("NVDA", "revenue", 2021, "Q2")

    assert q1.value == Decimal(3_080_000_000) and q1.period_end == date(2020, 4, 26)
    assert q2.value == Decimal(3_866_000_000) and q2.period_end == date(2020, 7, 26)


def test_nvidias_capex_comes_from_the_productive_assets_concept() -> None:
    assert (
        row("NVDA", "capex", 2025, "FY").source_concept
        == "us-gaap:PaymentsToAcquireProductiveAssets"
    )


def test_deere_reports_total_revenues_and_no_cost_of_revenue() -> None:
    assert row("DE", "revenue", 2019, "FY").value == Decimal(39_258_000_000)
    assert row("DE", "revenue", 2019, "FY").source_concept == "us-gaap:Revenues"
    assert "cost_of_revenue" in resolved("DE").no_series


def test_alphabet_has_the_period_end_share_count_and_no_gross_profit() -> None:
    shares = row("GOOGL", "shares_outstanding", 2025, "FY")

    assert shares.value == Decimal(12_088_000_000)
    assert shares.source_concept == "us-gaap:CommonStockSharesOutstanding"
    assert "gross_profit" in resolved("GOOGL").no_series


def test_nvidias_fiscal_2023_quarters_are_on_the_same_basis_as_its_year() -> None:
    # The quarters were printed before the 10-for-1 split of June 2024 (0.64, 0.26 and 0.27), the
    # year in the 10-K of February 2025 after it (0.17): the quarters have to be divided by ten.
    quarters = [row("NVDA", "eps_diluted", 2023, q) for q in ("Q1", "Q2", "Q3")]
    year = row("NVDA", "eps_diluted", 2023, "FY")

    assert [q.value for q in quarters] == [Decimal("0.064"), Decimal("0.026"), Decimal("0.027")]
    assert [q.split_factor for q in quarters] == [10, 10, 10]
    assert (year.value, year.split_factor) == (Decimal("0.17"), Decimal(1))
    raw = [row("NVDA", "eps_diluted", 2023, q, split_table=False).value for q in ("Q1", "Q2", "Q3")]
    assert raw == [Decimal("0.64"), Decimal("0.26"), Decimal("0.27")]  # the filings' own figures


def test_nvidias_dividend_and_share_series_cross_two_splits_without_a_break() -> None:
    q4 = row("NVDA", "dividends_per_share", 2023, "Q4")
    shares = row("NVDA", "diluted_shares", 2023, "Q3")

    assert q4.value == Decimal("0.004") and q4.derivation == "fy_minus_9m"  # was -0.104
    assert row("NVDA", "dividends_per_share", 2023, "FY").value == Decimal("0.016")
    # 2,499 M printed in 2023, times the 10 of June 2024; the year (printed in 2025) is not moved.
    assert shares.value == Decimal(24_990_000_000)
    assert abs(shares.value / row("NVDA", "diluted_shares", 2023, "FY").value - 1) < Decimal("0.01")


def test_alphabets_2019_earnings_per_share_is_moved_by_the_20_for_1_split_of_2022() -> None:
    eps = row("GOOGL", "eps_diluted", 2019, "FY")

    assert (eps.value, eps.split_factor) == (Decimal("2.458"), Decimal(20))  # 49.16 as printed
    # cited to the 10-K for fiscal 2019, the first filing that printed 49.16, not to the one of
    # fiscal 2021 that repeated it
    assert eps.source_accession == "0001652044-20-000008"


@pytest.mark.parametrize("ticker", ["AAPL", "COST", "NVDA", "DE", "GOOGL"])
def test_every_fixture_resolves_one_row_per_metric_and_period_and_every_row_has_a_source(
    ticker: str,
) -> None:
    rows = resolved(ticker).rows
    keys = [(r.metric, r.fiscal_year, r.fiscal_period) for r in rows]

    assert len(rows) > 500 and len(keys) == len(set(keys))
    assert all(r.source_fact_ids and r.source_accession for r in rows)
    assert all(
        (r.period_start is None) == (CONCEPT_MAP.metrics[r.metric].kind == "stock") for r in rows
    )


@pytest.mark.parametrize("ticker", ["AAPL", "COST", "DE", "GOOGL"])
def test_the_four_quarters_of_revenue_add_up_to_the_year(ticker: str) -> None:
    by_year: dict[int, dict[str, Decimal]] = {}
    for r in resolved(ticker).rows:
        if r.metric == "revenue" and r.fiscal_year >= 2021:
            by_year.setdefault(r.fiscal_year, {})[r.fiscal_period] = r.value

    complete = {y: v for y, v in by_year.items() if set(v) == {"Q1", "Q2", "Q3", "Q4", "FY"}}
    assert complete
    for year, v in complete.items():
        total = v["Q1"] + v["Q2"] + v["Q3"] + v["Q4"]
        assert abs(total - v["FY"]) <= Decimal("0.002") * v["FY"], f"{ticker} {year}"


def test_resolving_twice_gives_the_same_rows() -> None:
    payload = load_facts_fixture("AAPL")
    flat = flatten_company_facts(payload, ended_on_or_after=date(2017, 1, 1)).facts
    facts = [IdentifiedFact(i, f) for i, f in enumerate(flat, start=1)]
    calendar = build_calendar(filing_rows(facts), facts)

    first = resolve_company("AAPL", facts, calendar, CONCEPT_MAP)
    second = resolve_company("AAPL", facts, calendar, CONCEPT_MAP)

    assert first.rows == second.rows
