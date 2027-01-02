"""Resolving facts into metrics (spec xbrl-facts.md 6), on small hand-made companies."""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from marketlens.ingestion.metrics import (
    Calendar,
    ConceptMap,
    FilingRow,
    IdentifiedFact,
    ResolvedRow,
    build_calendar,
    classify,
    latest,
    resolve_company,
    with_share_scale,
)
from marketlens.ingestion.xbrl import Fact

# A company whose fiscal 2024 runs 2023-10-01 to 2024-09-28 (like a September filer).
PRIOR_END = date(2023, 9, 30)
Q1, Q2, Q3, FY = date(2023, 12, 30), date(2024, 3, 30), date(2024, 6, 29), date(2024, 9, 28)
START = PRIOR_END + timedelta(days=1)
ACC = {
    "Q1": "0000000001-24-000001",
    "Q2": "0000000001-24-000002",
    "Q3": "0000000001-24-000003",
    "FY": "0000000001-24-000004",
    "LATER": "0000000001-25-000001",
}
FILED = {
    "Q1": date(2024, 2, 1),
    "Q2": date(2024, 5, 1),
    "Q3": date(2024, 8, 1),
    "FY": date(2024, 11, 1),
}


def concept_map(**metrics: dict[str, Any]) -> ConceptMap:
    defaults: dict[str, dict[str, Any]] = {
        "revenue": {
            "label": "Revenue",
            "kind": "flow",
            "unit": "USD",
            "concepts": ["us-gaap:Revenues", "us-gaap:SalesRevenueNet"],
        }
    }
    defaults.update(metrics)
    return ConceptMap.model_validate({"version": 1, "metrics": defaults})


def filings() -> list[FilingRow]:
    ends = {"Q1": Q1, "Q2": Q2, "Q3": Q3, "FY": FY}
    return [
        FilingRow(ACC[p], "10-K" if p == "FY" else "10-Q", FILED[p], ends[p], 2024, p)
        for p in ("Q1", "Q2", "Q3", "FY")
    ]


def fact(
    concept: str,
    start: date | None,
    end: date,
    value: int | str,
    accn: str = ACC["FY"],
    filed: date | None = None,
    unit: str = "USD",
    taxonomy: str = "us-gaap",
    frame: str | None = None,
    form: str = "10-K",
) -> Fact:
    return Fact(
        taxonomy=taxonomy,
        concept=concept,
        unit=unit,
        value=Decimal(value),
        period_start=start,
        period_end=end,
        accession_no=accn,
        form=form,
        filed_on=filed or date(2024, 11, 1),
        filing_fy=2024,
        filing_fp="FY",
        frame=frame,
    )


def identified(*facts: Fact) -> list[IdentifiedFact]:
    return [IdentifiedFact(i, f) for i, f in enumerate(facts, start=1)]


def resolve(
    facts: list[Fact], cmap: ConceptMap | None = None, rows: list[FilingRow] | None = None
) -> Any:
    stored = identified(*facts)
    calendar = build_calendar(rows if rows is not None else filings(), stored)
    return resolve_company("TEST", stored, calendar, cmap or concept_map())


def by_period(result: Any, metric: str = "revenue") -> dict[str, ResolvedRow]:
    return {r.fiscal_period: r for r in result.rows if r.metric == metric}


def full_year(concept: str = "Revenues", scale: int = 1) -> list[Fact]:
    """Q1..Q3 discrete in their 10-Qs, the year in the 10-K, no discrete Q4."""
    return [
        fact(concept, START, Q1, 100 * scale, ACC["Q1"], FILED["Q1"], form="10-Q"),
        fact(concept, Q1 + timedelta(days=1), Q2, 110 * scale, ACC["Q2"], FILED["Q2"], form="10-Q"),
        fact(concept, Q2 + timedelta(days=1), Q3, 120 * scale, ACC["Q3"], FILED["Q3"], form="10-Q"),
        fact(concept, START, FY, 480 * scale, ACC["FY"], FILED["FY"]),
        fact(concept, START, Q2, 210 * scale, ACC["Q2"], FILED["Q2"], form="10-Q"),
        fact(concept, START, Q3, 330 * scale, ACC["Q3"], FILED["Q3"], form="10-Q"),
    ]


# --------------------------------------------------------------------------------------
# The calendar
# --------------------------------------------------------------------------------------


def test_the_calendar_holds_each_periods_end_and_the_year_start_from_the_10ks_annual_fact() -> None:
    calendar = build_calendar(filings(), identified(*full_year()))
    year = calendar.years[2024]

    assert year.ends == {"Q1": Q1, "Q2": Q2, "Q3": Q3, "FY": FY}
    assert year.fy_start == START
    assert calendar.by_end[Q2] == (2024, "Q2") and calendar.by_accession[ACC["FY"]] == (2024, "FY")
    assert calendar.previous_end(2024, "Q1") == PRIOR_END
    assert calendar.previous_end(2024, "Q2") == Q1 and calendar.previous_end(2024, "FY") == Q3


def test_without_annual_facts_the_year_starts_the_day_after_the_previous_one_ends() -> None:
    earlier = FilingRow("0000000001-23-000009", "10-K", date(2023, 11, 1), PRIOR_END, 2023, "FY")
    calendar = build_calendar([earlier, *filings()], [])

    assert calendar.years[2023].fy_start is None
    assert calendar.years[2024].fy_start == START


def test_unlabelled_or_unknown_filings_are_left_out_and_duplicate_labels_count() -> None:
    odd = [
        FilingRow("0000000001-24-000090", "10-Q", date(2024, 2, 1), Q1, None, None),
        FilingRow("0000000001-24-000091", "10-Q", date(2024, 2, 1), None, 2024, "Q1"),
        FilingRow("0000000001-24-000092", "10-K", date(2024, 2, 1), FY, 2024, "Q4"),
    ]
    twin = FilingRow("0000000001-24-000099", "10-Q", date(2024, 3, 1), Q1, 2024, "Q1")

    calendar = build_calendar([*filings(), *odd, twin], [])

    assert calendar.warnings["duplicate_label"] == 1
    assert calendar.by_accession[twin.accession_no] == (2024, "Q1")  # the later filing wins
    assert ACC["Q1"] not in calendar.by_accession
    assert set(calendar.years[2024].ends) == {"Q1", "Q2", "Q3", "FY"}


# --------------------------------------------------------------------------------------
# Shapes (6.3)
# --------------------------------------------------------------------------------------


def classify_one(
    f: Fact, calendar: Calendar | None = None
) -> tuple[list[tuple[str, str]], str | None]:
    cal = calendar or build_calendar(filings(), identified(*full_year()))
    slots, reason = classify(IdentifiedFact(1, f), cal)
    return [(s.kind, s.period) for s in slots], reason


def test_a_fact_starting_where_the_year_starts_is_cumulative() -> None:
    assert classify_one(fact("A", START, Q2, 1)) == ([("cum", "Q2")], None)
    assert classify_one(fact("A", START, FY, 1)) == ([("cum", "FY")], None)


def test_the_first_quarter_is_both_cumulative_and_discrete() -> None:
    assert classify_one(fact("A", START, Q1, 1)) == ([("cum", "Q1"), ("disc", "Q1")], None)


def test_a_fact_starting_the_day_after_the_previous_period_is_discrete_and_the_last_is_q4() -> None:
    assert classify_one(fact("A", Q1 + timedelta(days=1), Q2, 1)) == ([("disc", "Q2")], None)
    assert classify_one(fact("A", Q3 + timedelta(days=1), FY, 1)) == ([("disc", "FY")], None)


def test_a_16_week_fourth_quarter_is_found_by_its_dates_not_its_length() -> None:
    long_q4 = fact("A", Q3 + timedelta(days=1), FY, 1)

    assert (FY - Q3).days > 90
    assert classify_one(long_q4)[0] == [("disc", "FY")]


def test_an_instant_at_a_period_end_is_a_stock() -> None:
    assert classify_one(fact("Assets", None, Q3, 1)) == ([("stock", "Q3")], None)


def test_other_periods_are_odd_or_outside_the_calendar() -> None:
    assert classify_one(fact("A", date(2023, 11, 1), Q2, 1)) == ([], "odd_period")
    assert classify_one(fact("A", date(2022, 10, 1), date(2022, 12, 31), 1)) == (
        [],
        "outside_calendar",
    )
    assert classify_one(fact("Assets", None, date(2022, 9, 30), 1)) == ([], "outside_calendar")


def test_a_cover_page_fact_belongs_to_its_filings_period() -> None:
    cover = fact(
        "EntityCommonStockSharesOutstanding",
        None,
        date(2024, 7, 20),
        5,
        ACC["Q3"],
        unit="shares",
        taxonomy="dei",
    )

    assert classify_one(cover) == ([("stock", "Q3")], None)
    unknown = fact(
        "EntityCommonStockSharesOutstanding",
        None,
        date(2024, 7, 20),
        5,
        "0000000002-24-000001",
        taxonomy="dei",
    )
    assert classify_one(unknown) == ([], "outside_calendar")


@pytest.mark.parametrize(
    ("period", "frame", "reason"),
    [
        ((START, FY), "CY2024", None),
        ((START, FY), "CY2024Q3", "shape_conflict"),
        ((START, FY), "CY2024Q3I", "shape_conflict"),
        ((Q1 + timedelta(days=1), Q2), "CY2024Q1", None),
        ((Q1 + timedelta(days=1), Q2), "CY2024", "shape_conflict"),
        ((START, Q2), "CY2024Q1", "shape_conflict"),  # six months carry no frame
        ((START, Q1), "CY2023Q4", None),
        ((None, Q2), "CY2024Q1I", None),
        ((None, Q2), "CY2024Q1", "shape_conflict"),
    ],
)
def test_a_frame_that_contradicts_the_dates_skips_the_fact(
    period: tuple[date | None, date], frame: str, reason: str | None
) -> None:
    assert classify_one(fact("A", period[0], period[1], 1, frame=frame))[1] == reason


# --------------------------------------------------------------------------------------
# Repeats and restatements (6.4, 6.5)
# --------------------------------------------------------------------------------------


def stored(value: int | str, filed: date, accn: str = "0000000001-25-000001") -> IdentifiedFact:
    return IdentifiedFact(int(filed.strftime("%j")), fact("A", START, FY, value, accn, filed))


def test_a_value_repeated_by_later_filings_is_cited_to_the_first_filing_that_printed_it() -> None:
    pick = latest(
        [
            stored(100, date(2024, 11, 1), "0000000001-24-000001"),
            stored(100, date(2026, 11, 1), "0000000001-26-000001"),
            stored(100, date(2025, 11, 1), "0000000001-25-000001"),
        ]
    )

    assert pick.stored.fact.accession_no == "0000000001-24-000001"
    assert pick.last_filed_on == date(2026, 11, 1) and not pick.restated


def test_a_changed_value_moves_the_citation_to_the_filing_where_it_first_appears() -> None:
    pick = latest(
        [
            stored(100, date(2024, 11, 1), "0000000001-24-000001"),
            stored(120, date(2025, 11, 1), "0000000001-25-000001"),
            stored(120, date(2026, 11, 1), "0000000001-26-000001"),
        ]
    )

    assert pick.value == 120 and pick.restated
    assert pick.stored.fact.accession_no == "0000000001-25-000001"


def test_a_value_that_went_away_and_came_back_is_cited_to_where_it_came_back() -> None:
    pick = latest(
        [
            stored(100, date(2024, 11, 1), "0000000001-24-000001"),
            stored(120, date(2025, 11, 1), "0000000001-25-000001"),
            stored(100, date(2026, 11, 1), "0000000001-26-000001"),
        ]
    )

    assert pick.stored.fact.accession_no == "0000000001-26-000001" and pick.restated


def test_a_rounding_revision_is_not_a_restatement_but_a_larger_one_is() -> None:
    rounding = latest(
        [stored("5145900000", date(2024, 1, 1)), stored("5146000000", date(2025, 1, 1))]
    )
    revised = latest([stored(1229, date(2024, 1, 1)), stored(1828, date(2025, 1, 1))])

    assert rounding.value == Decimal("5146000000") and not rounding.restated
    assert revised.value == 1828 and revised.restated


def test_a_value_that_was_zero_and_is_not_is_restated() -> None:
    assert latest([stored(0, date(2024, 1, 1)), stored(5, date(2025, 1, 1))]).restated


def test_a_later_filings_value_replaces_the_original_in_the_resolved_row() -> None:
    facts = [
        *full_year(),
        fact("Revenues", START, FY, 500, ACC["LATER"], date(2025, 11, 1), form="10-K"),
    ]

    row = by_period(resolve(facts))["FY"]

    assert row.value == 500 and row.restated and row.source_accession == ACC["LATER"]


# --------------------------------------------------------------------------------------
# Flows: reported and derived quarters (6.7)
# --------------------------------------------------------------------------------------


def test_reported_quarters_year_and_a_derived_fourth_quarter() -> None:
    rows = by_period(resolve(full_year()))

    assert {p: r.value for p, r in rows.items()} == {
        "Q1": 100, "Q2": 110, "Q3": 120, "Q4": 150, "FY": 480,
    }  # fmt: skip
    assert {p: r.derivation for p, r in rows.items()} == {
        "Q1": "reported", "Q2": "reported", "Q3": "reported", "Q4": "fy_minus_9m", "FY": "reported",
    }  # fmt: skip


def test_the_derived_fourth_quarter_has_its_dates_and_both_sources() -> None:
    facts = full_year()

    q4 = by_period(resolve(facts))["Q4"]

    assert (q4.period_start, q4.period_end, q4.value) == (
        Q3 + timedelta(days=1),
        FY,
        Decimal(150),
    )
    assert q4.source_accession == ACC["FY"] and q4.source_fact_ids == (4, 6)
    assert q4.source_concept == "us-gaap:Revenues" and q4.unit == "USD"


def test_a_reported_fourth_quarter_wins_over_the_difference() -> None:
    facts = [
        *full_year(),
        fact("Revenues", Q3 + timedelta(days=1), FY, 150, ACC["FY"]),
    ]

    result = resolve(facts)
    q4 = by_period(result)["Q4"]

    assert q4.derivation == "reported" and q4.value == 150
    assert result.warnings["derivation_conflict"] == 0


def test_a_reported_quarter_that_disagrees_with_the_difference_is_kept_and_counted() -> None:
    facts = [
        *full_year(),
        fact("Revenues", Q3 + timedelta(days=1), FY, 140, ACC["FY"]),
    ]

    result = resolve(facts)

    assert by_period(result)["Q4"].value == 140 and result.warnings["derivation_conflict"] == 1


def test_year_to_date_only_statements_give_derived_second_and_third_quarters() -> None:
    cash = [
        fact("NetCash", START, Q1, 30, ACC["Q1"], FILED["Q1"], form="10-Q"),
        fact("NetCash", START, Q2, 70, ACC["Q2"], FILED["Q2"], form="10-Q"),
        fact("NetCash", START, Q3, 120, ACC["Q3"], FILED["Q3"], form="10-Q"),
        fact("NetCash", START, FY, 200, ACC["FY"]),
    ]
    cmap = concept_map(
        cash_flow={"label": "x", "kind": "flow", "unit": "USD", "concepts": ["us-gaap:NetCash"]}
    )

    rows = by_period(resolve(cash, cmap), "cash_flow")

    assert {p: r.value for p, r in rows.items()} == {
        "Q1": 30,
        "Q2": 40,
        "Q3": 50,
        "Q4": 80,
        "FY": 200,
    }
    assert [rows[p].derivation for p in ("Q1", "Q2", "Q3", "Q4", "FY")] == [
        "reported", "ytd_difference", "ytd_difference", "fy_minus_9m", "reported",
    ]  # fmt: skip
    assert (
        rows["Q2"].period_start == Q1 + timedelta(days=1)
        and rows["Q2"].source_accession == ACC["Q2"]
    )


# -- the guard on derived quarters (6.7) --------------------------------------------------

POSITIVE = {
    "label": "Revenue",
    "kind": "flow",
    "unit": "USD",
    "non_negative": True,
    "concepts": ["us-gaap:Revenues"],
}
LATER_ACC = ["0000000001-25-000002", "0000000001-25-000003"]


def nine_months_and_year(nine: int, year: int, reported_q4: int | None = None) -> list[Fact]:
    facts = [
        fact("Revenues", START, Q3, nine, ACC["Q3"], FILED["Q3"], form="10-Q"),
        fact("Revenues", START, FY, year, ACC["FY"], FILED["FY"]),
    ]
    if reported_q4 is not None:
        facts.append(fact("Revenues", Q3 + timedelta(days=1), FY, reported_q4))
    return facts


def q4_rows(facts: list[Fact], cmap: ConceptMap | None = None) -> tuple[list[ResolvedRow], Any]:
    result = resolve(facts, cmap or concept_map(revenue=POSITIVE))
    return [r for r in result.rows if r.fiscal_period == "Q4"], result


def test_a_derived_quarter_below_zero_is_refused_for_a_metric_that_cannot_be_negative() -> None:
    rows, result = q4_rows(nine_months_and_year(500, 480))

    assert rows == [] and result.warnings["derived_impossible"] == 1


def test_a_metric_that_can_be_negative_keeps_its_negative_quarter() -> None:
    rows, result = q4_rows(nine_months_and_year(500, 480), concept_map())

    assert [r.value for r in rows] == [-20] and result.warnings["derived_impossible"] == 0


def test_a_refused_difference_costs_nothing_where_the_quarter_was_reported() -> None:
    rows, result = q4_rows(nine_months_and_year(500, 480, reported_q4=120))

    assert [(r.value, str(r.derivation)) for r in rows] == [(Decimal(120), "reported")]
    assert (
        result.warnings["derived_impossible"] == 0 and result.warnings["derivation_conflict"] == 0
    )


def test_a_figure_revised_after_the_other_was_last_printed_may_be_on_another_basis() -> None:
    recast = [*nine_months_and_year(330, 480), fact("Revenues", START, FY, 560, LATER_ACC[0],
                                                    date(2025, 11, 1))]  # fmt: skip

    rows, result = q4_rows(recast)

    assert rows == [] and result.warnings["derived_basis"] == 1


def test_the_other_figure_printed_again_after_the_revision_is_on_the_same_basis() -> None:
    recast = [
        *nine_months_and_year(330, 480),
        fact("Revenues", START, FY, 560, LATER_ACC[0], date(2025, 11, 1)),
        fact("Revenues", START, Q3, 330, LATER_ACC[1], date(2025, 12, 1), form="10-Q"),
    ]

    rows, result = q4_rows(recast)

    assert [r.value for r in rows] == [230] and result.warnings["derived_basis"] == 0


def test_a_small_revision_does_not_stop_a_derived_quarter() -> None:
    nudged = [*nine_months_and_year(330, 480),
              fact("Revenues", START, FY, 481, LATER_ACC[0], date(2025, 11, 1))]  # fmt: skip

    rows, result = q4_rows(nudged)

    assert [r.value for r in rows] == [151] and result.warnings["derived_basis"] == 0


def test_the_earlier_figure_revised_after_the_year_was_last_printed_counts_too() -> None:
    late_nine_months = fact("Revenues", START, Q3, 400, LATER_ACC[0], date(2025, 8, 1), form="10-Q")
    recast = [*nine_months_and_year(330, 480), late_nine_months]

    rows, result = q4_rows(recast)

    assert rows == [] and result.warnings["derived_basis"] == 1


def test_per_share_and_weighted_figures_are_never_derived() -> None:
    eps = [
        fact("EPS", START, Q1, "1.00", ACC["Q1"], FILED["Q1"], unit="USD/shares", form="10-Q"),
        fact("EPS", START, Q2, "2.10", ACC["Q2"], FILED["Q2"], unit="USD/shares", form="10-Q"),
        fact("EPS", START, Q3, "3.30", ACC["Q3"], FILED["Q3"], unit="USD/shares", form="10-Q"),
        fact("EPS", START, FY, "4.80", ACC["FY"], unit="USD/shares"),
    ]
    cmap = concept_map(
        eps={
            "label": "x",
            "kind": "flow",
            "unit": "USD/shares",
            "additive": False,
            "concepts": ["us-gaap:EPS"],
        }
    )

    rows = by_period(resolve(eps, cmap), "eps")

    assert set(rows) == {"Q1", "FY"}  # Q2 and Q3 exist only as year-to-date, and Q4 has no discrete


def test_a_reported_discrete_per_share_quarter_is_kept() -> None:
    facts = [
        fact("EPS", Q3 + timedelta(days=1), FY, "1.50", ACC["FY"], unit="USD/shares"),
        fact("EPS", START, FY, "4.80", ACC["FY"], unit="USD/shares"),
    ]
    cmap = concept_map(
        eps={
            "label": "x",
            "kind": "flow",
            "unit": "USD/shares",
            "additive": False,
            "concepts": ["us-gaap:EPS"],
        }
    )

    assert by_period(resolve(facts, cmap), "eps")["Q4"].value == Decimal("1.50")


def test_a_missing_third_quarter_filing_means_no_fourth_quarter() -> None:
    no_q3 = [f for f in filings() if f.fiscal_period != "Q3"]

    rows = by_period(resolve(full_year(), rows=no_q3))

    assert "Q4" not in rows and "Q3" not in rows and set(rows) == {"Q1", "Q2", "FY"}


def test_the_difference_needs_both_cumulative_figures() -> None:
    facts = [f for f in full_year() if f.period_end != Q3]  # no Q3 at all

    assert "Q4" not in by_period(resolve(facts))


# --------------------------------------------------------------------------------------
# Concepts (6.6)
# --------------------------------------------------------------------------------------


def test_the_first_concept_with_a_value_wins_period_by_period_across_a_switch() -> None:
    old = [
        fact("SalesRevenueNet", START, Q1, 100, ACC["Q1"], FILED["Q1"], form="10-Q"),
        fact("SalesRevenueNet", START, FY, 480, ACC["FY"]),
    ]
    new = [fact("Revenues", Q1 + timedelta(days=1), Q2, 110, ACC["Q2"], FILED["Q2"], form="10-Q")]

    result = resolve([*old, *new])
    rows = by_period(result)

    assert (rows["Q1"].source_concept, rows["Q2"].source_concept) == (
        "us-gaap:SalesRevenueNet",
        "us-gaap:Revenues",
    )
    assert result.concept_usage["revenue"] == {"us-gaap:SalesRevenueNet": 2, "us-gaap:Revenues": 1}


def test_two_concepts_that_disagree_for_a_period_are_counted_and_the_first_is_kept() -> None:
    facts = [
        fact("Revenues", START, FY, 480, ACC["FY"]),
        fact("SalesRevenueNet", START, FY, 430, ACC["FY"]),
    ]

    result = resolve(facts)

    assert by_period(result)["FY"].value == 480 and result.warnings["concept_conflict"] == 1


def test_two_concepts_that_agree_are_not_a_conflict() -> None:
    facts = [
        fact("Revenues", START, FY, 480, ACC["FY"]),
        fact("SalesRevenueNet", START, FY, 480, ACC["FY"]),
    ]

    assert resolve(facts).warnings["concept_conflict"] == 0


def test_a_derivation_uses_one_concept_for_both_operands() -> None:
    facts = [
        fact("Revenues", START, FY, 480, ACC["FY"]),  # the first concept has the year only
        fact("SalesRevenueNet", START, FY, 480, ACC["FY"], filed=date(2024, 11, 2)),
        fact("SalesRevenueNet", START, Q3, 330, ACC["Q3"], FILED["Q3"], form="10-Q"),
    ]

    q4 = by_period(resolve(facts))["Q4"]

    assert q4.source_concept == "us-gaap:SalesRevenueNet" and q4.value == 150


def test_a_fact_in_another_unit_is_ignored_and_counted() -> None:
    facts = [fact("Revenues", START, FY, 480, ACC["FY"], unit="EUR")]

    result = resolve(facts)

    assert (
        result.rows == []
        and result.warnings["unit_mismatch"] == 1
        and result.no_series == ["revenue"]
    )


def test_a_metric_with_no_concept_is_listed_as_no_series() -> None:
    assert resolve([]).no_series == ["revenue"]


# --------------------------------------------------------------------------------------
# Stocks (balance sheet)
# --------------------------------------------------------------------------------------


STOCK = {"label": "Assets", "kind": "stock", "unit": "USD", "concepts": ["us-gaap:Assets"]}


def test_stocks_are_taken_at_each_period_end_and_the_year_end_is_fy() -> None:
    facts = [
        fact("Assets", None, Q1, 10, ACC["Q1"], FILED["Q1"], form="10-Q"),
        fact("Assets", None, Q3, 30, ACC["Q3"], FILED["Q3"], form="10-Q"),
        fact("Assets", None, FY, 40, ACC["FY"]),
        fact("Assets", None, PRIOR_END, 5, ACC["Q1"], FILED["Q1"], form="10-Q"),  # a comparative
    ]

    rows = by_period(resolve(facts, concept_map(assets=STOCK)), "assets")

    assert {p: r.value for p, r in rows.items()} == {"Q1": 10, "Q3": 30, "FY": 40}
    assert all(r.period_start is None and r.derivation == "reported" for r in rows.values())


def test_a_stock_repeated_in_a_later_filing_takes_the_later_value() -> None:
    facts = [
        fact("Assets", None, FY, 40, ACC["FY"]),
        fact("Assets", None, FY, 41, ACC["LATER"], date(2025, 11, 1)),
    ]

    row = by_period(resolve(facts, concept_map(assets=STOCK)), "assets")["FY"]

    assert row.value == 41 and row.source_accession == ACC["LATER"]


SHARES = {
    "label": "Shares",
    "kind": "stock",
    "unit": "shares",
    "choice": "company",
    "by": "order",
    "concepts": ["us-gaap:CommonStockSharesOutstanding", "dei:EntityCommonStockSharesOutstanding"],
}


def test_a_company_with_a_period_end_count_never_gets_a_cover_count() -> None:
    facts = [
        fact("CommonStockSharesOutstanding", None, FY, 1000, unit="shares"),
        fact(
            "EntityCommonStockSharesOutstanding",
            None,
            date(2024, 10, 20),
            1010,
            ACC["FY"],
            unit="shares",
            taxonomy="dei",
        ),
        fact(
            "EntityCommonStockSharesOutstanding",
            None,
            date(2024, 7, 20),
            990,
            ACC["Q3"],
            unit="shares",
            taxonomy="dei",
        ),
    ]

    rows = by_period(resolve(facts, concept_map(shares=SHARES)), "shares")

    assert (
        set(rows) == {"FY"} and rows["FY"].source_concept == "us-gaap:CommonStockSharesOutstanding"
    )


def test_by_coverage_a_thin_period_end_series_gives_way_to_the_full_cover_series() -> None:
    cover_dates = {Q1: date(2024, 2, 10), Q3: date(2024, 8, 9), FY: date(2024, 11, 20)}
    facts = [fact("CommonStockSharesOutstanding", None, FY, 1000, unit="shares")] + [
        fact(
            "EntityCommonStockSharesOutstanding",
            None,
            cover_dates[end],
            1000 + i,
            ACC[period],
            unit="shares",
            taxonomy="dei",
        )
        for i, (end, period) in enumerate([(Q1, "Q1"), (Q3, "Q3"), (FY, "FY")])
    ]
    stored = identified(*facts)
    cmap = concept_map(shares={**SHARES, "by": "coverage"})

    result = resolve_company("TEST", stored, build_calendar(filings(), stored), cmap)
    rows = {r.fiscal_period: r for r in result.rows if r.metric == "shares"}

    assert {p: r.value for p, r in rows.items()} == {"Q1": 1000, "Q3": 1001, "FY": 1002}
    assert {r.source_concept for r in rows.values()} == {"dei:EntityCommonStockSharesOutstanding"}
    # each row says, through its source fact, the date the count is as of: the cover date
    as_of = {p: stored[r.source_fact_ids[0] - 1].fact.period_end for p, r in rows.items()}
    assert as_of == {"Q1": cover_dates[Q1], "Q3": cover_dates[Q3], "FY": cover_dates[FY]}
    assert all(rows[p].period_end != as_of[p] for p in rows)  # not the fiscal period end
    assert result.lost_periods == {}


def test_a_company_with_only_cover_counts_gets_them_for_its_whole_series() -> None:
    facts = [
        fact(
            "EntityCommonStockSharesOutstanding",
            None,
            date(2024, 10, 20),
            1010,
            ACC["FY"],
            unit="shares",
            taxonomy="dei",
        ),
        fact(
            "EntityCommonStockSharesOutstanding",
            None,
            date(2024, 7, 20),
            990,
            ACC["Q3"],
            unit="shares",
            taxonomy="dei",
        ),
    ]

    rows = by_period(resolve(facts, concept_map(shares=SHARES)), "shares")

    assert {p: r.value for p, r in rows.items()} == {"Q3": 990, "FY": 1010}
    assert rows["Q3"].period_end == Q3  # the filing's period, not the cover date


LONG_TERM_DEBT = {
    "label": "Long-term debt",
    "kind": "stock",
    "unit": "USD",
    "choice": "company",
    "concepts": ["us-gaap:LongTermDebtNoncurrent", "us-gaap:LongTermDebt"],
}


def debt(concept: str, end: date, accn: str, value: int = 10) -> Any:
    return fact(concept, None, end, value, accn, FILED[{Q1: "Q1", Q3: "Q3", FY: "FY"}[end]])


def test_a_company_choice_takes_the_concept_with_the_most_periods_not_the_first() -> None:
    facts = [
        debt("LongTermDebtNoncurrent", FY, ACC["FY"], 10),
        debt("LongTermDebt", Q1, ACC["Q1"], 20),
        debt("LongTermDebt", Q3, ACC["Q3"], 21),
        debt("LongTermDebt", FY, ACC["FY"], 22),
    ]

    result = resolve(facts, concept_map(debt=LONG_TERM_DEBT))
    rows = by_period(result, "debt")

    assert {p: r.value for p, r in rows.items()} == {"Q1": 20, "Q3": 21, "FY": 22}
    assert {r.source_concept for r in rows.values()} == {"us-gaap:LongTermDebt"}
    assert result.lost_periods == {} and result.warnings["periods_lost"] == 0


def test_a_tie_in_coverage_goes_to_the_concept_listed_first() -> None:
    facts = [
        debt("LongTermDebt", Q1, ACC["Q1"], 20),
        debt("LongTermDebtNoncurrent", Q1, ACC["Q1"], 10),
        debt("LongTermDebtNoncurrent", FY, ACC["FY"], 11),
        debt("LongTermDebt", FY, ACC["FY"], 21),
    ]

    rows = by_period(resolve(facts, concept_map(debt=LONG_TERM_DEBT)), "debt")

    assert {r.source_concept for r in rows.values()} == {"us-gaap:LongTermDebtNoncurrent"}


def test_the_periods_a_company_loses_to_a_single_concept_are_reported() -> None:
    facts = [
        debt("LongTermDebtNoncurrent", Q1, ACC["Q1"]),
        debt("LongTermDebtNoncurrent", FY, ACC["FY"]),
        debt("LongTermDebt", Q3, ACC["Q3"]),  # only here: not used, and counted
    ]

    result = resolve(facts, concept_map(debt=LONG_TERM_DEBT))

    assert set(by_period(result, "debt")) == {"Q1", "FY"}
    assert result.lost_periods == {"debt": 1} and result.warnings["periods_lost"] == 1


def test_by_order_keeps_the_first_concept_even_where_another_has_more_periods() -> None:
    facts = [
        debt("LongTermDebtNoncurrent", FY, ACC["FY"], 10),
        debt("LongTermDebt", Q1, ACC["Q1"], 20),
        debt("LongTermDebt", FY, ACC["FY"], 22),
    ]

    rows = by_period(resolve(facts, concept_map(debt={**LONG_TERM_DEBT, "by": "order"})), "debt")

    assert {p: r.value for p, r in rows.items()} == {"FY": 10}


DIVIDENDS_PAID = {
    "label": "Dividends paid",
    "kind": "flow",
    "unit": "USD",
    "choice": "company",
    "concepts": ["us-gaap:PaymentsOfDividends", "us-gaap:PaymentsOfDividendsCommonStock"],
}


def broadcom_like_facts() -> list[Fact]:
    """Total dividends (common plus preferred) cumulative only; common alone also discrete."""
    return [
        fact("PaymentsOfDividends", START, Q1, 1372, ACC["Q1"], FILED["Q1"], form="10-Q"),
        fact("PaymentsOfDividends", START, Q2, 2753, ACC["Q2"], FILED["Q2"], form="10-Q"),
        fact("PaymentsOfDividends", START, Q3, 4139, ACC["Q3"], FILED["Q3"], form="10-Q"),
        fact("PaymentsOfDividends", START, FY, 5534, ACC["FY"], FILED["FY"]),
        fact(
            "PaymentsOfDividendsCommonStock", START, Q1, 1300, ACC["Q1"], FILED["Q1"], form="10-Q"
        ),
        fact(
            "PaymentsOfDividendsCommonStock",
            Q1 + timedelta(days=1),
            Q2,
            1306,
            ACC["Q2"],
            FILED["Q2"],
            form="10-Q",
        ),
        fact(
            "PaymentsOfDividendsCommonStock",
            Q2 + timedelta(days=1),
            Q3,
            1312,
            ACC["Q3"],
            FILED["Q3"],
            form="10-Q",
        ),
    ]


def test_by_period_the_total_and_the_common_only_figure_are_mixed_and_miss_the_year() -> None:
    mixed = concept_map(dividends={**DIVIDENDS_PAID, "choice": "period"})

    rows = by_period(resolve(broadcom_like_facts(), mixed), "dividends")

    total = sum(rows[p].value for p in ("Q1", "Q2", "Q3", "Q4"))
    assert total != rows["FY"].value  # Q2 and Q3 are the common-only figures


def test_one_company_concept_derives_the_quarters_it_lacks_so_they_add_up_to_the_year() -> None:
    rows = by_period(
        resolve(broadcom_like_facts(), concept_map(dividends=DIVIDENDS_PAID)), "dividends"
    )

    assert {r.source_concept for r in rows.values()} == {"us-gaap:PaymentsOfDividends"}
    assert sum(rows[p].value for p in ("Q1", "Q2", "Q3", "Q4")) == rows["FY"].value == 5534
    assert rows["Q2"].derivation == "ytd_difference" and rows["Q4"].derivation == "fy_minus_9m"


def test_the_newest_period_decides_which_concepts_may_be_chosen() -> None:
    # Three older periods under one concept, the newest (the year) only under the other: the
    # fuller series would lose the newest value, so the newer concept wins.
    facts = [
        debt("LongTermDebtNoncurrent", Q1, ACC["Q1"], 10),
        debt("LongTermDebtNoncurrent", Q3, ACC["Q3"], 11),
        debt("LongTermDebt", FY, ACC["FY"], 12),
    ]
    spec = {
        **LONG_TERM_DEBT,
        "concepts": ["us-gaap:LongTermDebtNoncurrent", "us-gaap:LongTermDebt"],
    }

    result = resolve(facts, concept_map(debt=spec))
    rows = by_period(result, "debt")

    assert {p: r.value for p, r in rows.items()} == {"FY": 12}
    assert result.lost_periods == {"debt": 2}


def test_among_the_concepts_with_the_newest_period_the_fullest_wins() -> None:
    facts = [
        debt("LongTermDebtNoncurrent", FY, ACC["FY"], 10),
        debt("LongTermDebt", Q1, ACC["Q1"], 20),
        debt("LongTermDebt", Q3, ACC["Q3"], 21),
        debt("LongTermDebt", FY, ACC["FY"], 22),
    ]

    rows = by_period(resolve(facts, concept_map(debt=LONG_TERM_DEBT)), "debt")

    assert {r.source_concept for r in rows.values()} == {"us-gaap:LongTermDebt"}


def test_a_changed_choice_is_counted_and_named_and_an_unchanged_one_is_not() -> None:
    facts = [
        debt("LongTermDebtNoncurrent", FY, ACC["FY"], 10),
        debt("LongTermDebt", FY, ACC["FY"], 11),
    ]
    stored = identified(*facts)
    calendar = build_calendar(filings(), stored)
    cmap = concept_map(debt=LONG_TERM_DEBT)
    first = "us-gaap:LongTermDebtNoncurrent"
    other = "us-gaap:LongTermDebt"

    flipped = resolve_company("TEST", stored, calendar, cmap, None, {"debt": other})
    same = resolve_company("TEST", stored, calendar, cmap, None, {"debt": first})
    new = resolve_company("TEST", stored, calendar, cmap, None, None)
    other_metric = resolve_company("TEST", stored, calendar, cmap, None, {"revenue": other})

    assert flipped.choice_changed == {"debt": (other, first)}
    assert flipped.warnings["concept_choice_changed"] == 1
    assert same.choice_changed == new.choice_changed == other_metric.choice_changed == {}
    assert same.warnings["concept_choice_changed"] == 0


PER_SHARE_DIVIDEND = {
    "label": "Dividends per share",
    "kind": "flow",
    "unit": "USD/shares",
    "non_negative": True,
    "cumulative_floor": True,
    "concepts": ["us-gaap:CommonStockDividendsPerShareDeclared"],
}
DPS = "CommonStockDividendsPerShareDeclared"


def dividend_facts(
    quarters: tuple[str, str, str], year: str, nine_months: str, q4: str | None = None
) -> list[Fact]:
    def make(start: date, end: date, value: str, accn: str, filed: date, form: str) -> Fact:
        return fact(DPS, start, end, value, accn, filed, unit="USD/shares", form=form)

    facts = [
        make(START, Q1, quarters[0], ACC["Q1"], FILED["Q1"], "10-Q"),
        make(Q1 + timedelta(days=1), Q2, quarters[1], ACC["Q2"], FILED["Q2"], "10-Q"),
        make(Q2 + timedelta(days=1), Q3, quarters[2], ACC["Q3"], FILED["Q3"], "10-Q"),
        make(START, Q3, nine_months, ACC["Q3"], FILED["Q3"], "10-Q"),
        make(START, FY, year, ACC["FY"], FILED["FY"], "10-K"),
    ]
    if q4 is not None:
        facts.append(make(Q3 + timedelta(days=1), FY, q4, ACC["FY"], FILED["FY"], "10-K"))
    return facts


def dividend_rows(facts: list[Fact], flag: bool = True) -> tuple[dict[str, ResolvedRow], Any]:
    spec = {**PER_SHARE_DIVIDEND, "cumulative_floor": flag}
    result = resolve(facts, concept_map(dps=spec))
    return by_period(result, "dps"), result


def test_a_year_that_is_one_quarters_rate_is_refused_and_so_is_the_quarter_derived_from_it() -> (
    None
):
    # Visa: the year and the nine months carry the quarterly rate.
    rows, result = dividend_rows(dividend_facts(("0.25", "0.25", "0.25"), "0.25", "0.25"))

    assert set(rows) == {"Q1", "Q2", "Q3"} and {r.derivation for r in rows.values()} == {"reported"}
    assert result.warnings["cumulative_refused"] == 2  # the year and the nine months
    assert [(m, y, p) for m, y, p, _, _ in result.cumulative_refusals] == [
        ("dps", 2024, "FY"),
        ("dps", 2024, "Q3"),
    ]
    assert result.cumulative_refusals[0][3:] == (Decimal("0.25"), Decimal("0.75"))


def test_a_year_that_adds_up_keeps_its_row_and_its_derived_fourth_quarter() -> None:
    rows, result = dividend_rows(dividend_facts(("0.25", "0.25", "0.25"), "1.00", "0.75"))

    assert rows["FY"].value == Decimal("1.00") and rows["Q4"].value == Decimal("0.25")
    assert rows["Q4"].derivation == "fy_minus_9m" and result.warnings["cumulative_refused"] == 0


def test_a_cent_of_rounding_and_one_percent_do_not_make_a_year_too_small() -> None:
    cents, _ = dividend_rows(dividend_facts(("0.13", "0.13", "0.13"), "0.51", "0.38"))
    percent, _ = dividend_rows(dividend_facts(("0.25", "0.25", "0.25"), "0.995", "0.75"))

    assert "FY" in cents and "FY" in percent  # 0.51 against 0.52, 0.995 against 0.75 + Q4 absent


def test_without_the_flag_or_without_reported_quarters_nothing_is_refused() -> None:
    unflagged, result = dividend_rows(
        dividend_facts(("0.25", "0.25", "0.25"), "0.25", "0.25"), flag=False
    )
    year_only = [
        fact(DPS, START, FY, "0.25", ACC["FY"], FILED["FY"], unit="USD/shares", form="10-K")
    ]
    alone, alone_result = dividend_rows(year_only)

    assert "FY" in unflagged and result.warnings["cumulative_refused"] == 0
    assert "FY" in alone and alone_result.warnings["cumulative_refused"] == 0


def test_a_period_choice_metric_still_falls_back_period_by_period() -> None:
    facts = [
        debt("LongTermDebtNoncurrent", FY, ACC["FY"], 10),
        debt("LongTermDebt", Q1, ACC["Q1"], 20),
    ]
    spec = {**LONG_TERM_DEBT, "choice": "period"}

    rows = by_period(resolve(facts, concept_map(debt=spec)), "debt")

    assert {p: r.source_concept.split(":")[1] for p, r in rows.items()} == {
        "Q1": "LongTermDebt",
        "FY": "LongTermDebtNoncurrent",
    }


def test_a_company_with_neither_gets_no_row_and_the_reason() -> None:
    result = resolve([], concept_map(shares=SHARES))

    assert "shares" in result.no_series and result.rows == []


# --------------------------------------------------------------------------------------
# The result
# --------------------------------------------------------------------------------------


def test_odd_and_conflicting_periods_are_counted_once_per_period() -> None:
    odd = fact("Revenues", date(2023, 11, 1), Q2, 1, ACC["Q2"])
    again = fact("Revenues", date(2023, 11, 1), Q2, 1, ACC["FY"])
    framed = fact("Revenues", START, FY, 1, frame="CY2024Q3")

    result = resolve([*full_year(), odd, again, framed])

    assert result.warnings["odd_period"] == 1 and result.warnings["shape_conflict"] == 1
    assert by_period(result)["FY"].value == 480


def test_the_resolver_is_idempotent_and_one_row_per_metric_and_period() -> None:
    first = resolve(full_year())
    second = resolve(full_year())

    assert first.rows == second.rows
    keys = Counter((r.metric, r.fiscal_year, r.fiscal_period) for r in first.rows)
    assert max(keys.values()) == 1


def test_derived_quarters_add_up_to_the_year() -> None:
    rows = by_period(resolve(full_year()))

    assert sum(rows[p].value for p in ("Q1", "Q2", "Q3", "Q4")) == rows["FY"].value


# --------------------------------------------------------------------------------------
# A year and its quarters (spec 6.12)
# --------------------------------------------------------------------------------------

M = 1_000_000
STARTS = {
    "Q1": START,
    "Q2": Q1 + timedelta(days=1),
    "Q3": Q2 + timedelta(days=1),
    "Q4": Q3 + timedelta(days=1),
    "FY": START,
}
ENDS = {"Q1": Q1, "Q2": Q2, "Q3": Q3, "Q4": FY, "FY": FY}
LATER = date(2025, 11, 1)  # the 10-K of the next year


def printed(
    accession: str, filed: date, concept: str = "Revenues", unit: str = "USD", **values: int | str
) -> list[Fact]:
    """What one filing prints of fiscal 2024: a period each, and M6 and M9 for the longer ones."""
    longer = {"M6": Q2, "M9": Q3}
    return [
        fact(concept, STARTS.get(p, START), ENDS.get(p) or longer[p], v, accession, filed, unit)
        for p, v in values.items()
    ]


def first_half(second: int, six_months: int) -> list[Fact]:
    """1,520 M in the first quarter, and a year, without which its start is not known."""
    return [
        *printed(ACC["Q1"], FILED["Q1"], Q1=1520 * M),
        *printed(ACC["Q2"], FILED["Q2"], Q2=second, M6=six_months),
        *printed(ACC["FY"], FILED["FY"], FY=6163 * M),
    ]


def values_of(result: Any, metric: str = "revenue") -> dict[str, Decimal]:
    return {p: row.value for p, row in by_period(result, metric).items()}


def test_a_quarter_printed_rounded_gives_way_to_the_exact_difference() -> None:
    # Cisco's dividends: 1,500 M for the second quarter, but 1,520 M and 3,041 M around it.
    second = by_period(resolve(first_half(1500 * M, 3041 * M)))["Q2"]

    assert second.value == 1521 * M and second.derivation == "ytd_difference"
    assert second.source_accession == ACC["Q2"] and len(second.source_fact_ids) == 2


@pytest.mark.parametrize("six_months", [3020 * M, 3120 * M, 3220 * M])
def test_a_round_quarter_stays_if_the_difference_agrees_is_round_too_or_is_far(
    six_months: int,
) -> None:
    rows = by_period(resolve(first_half(1500 * M, six_months)))

    assert "Q1" in rows and rows["Q2"].derivation == "reported"


def test_the_filing_that_prints_the_whole_year_again_replaces_older_quarters() -> None:
    # Marathon Petroleum: the later 10-K has all of the year, under another concept.
    old = [
        *printed(ACC["FY"], FILED["FY"], Q1=282 * M, Q2=335 * M, Q3=310 * M, Q4=311 * M),
        *printed(ACC["FY"], FILED["FY"], "SalesRevenueNet", FY=1111 * M),
    ]
    new = printed(
        ACC["LATER"],
        LATER,
        "SalesRevenueNet",
        Q1=253 * M,
        Q2=302 * M,
        Q3=276 * M,
        Q4=280 * M,
        FY=1111 * M,
    )

    result = resolve([*old, *new])

    assert values_of(result) == {
        "Q1": 253 * M,
        "Q2": 302 * M,
        "Q3": 276 * M,
        "Q4": 280 * M,
        "FY": 1111 * M,
    }
    assert {r.source_concept for r in result.rows} == {"us-gaap:SalesRevenueNet"}
    sources = {p: row.source_accession for p, row in by_period(result).items()}
    assert sources.pop("FY") == ACC["FY"]  # the first filing that printed this value
    assert set(sources.values()) == {ACC["LATER"]} and result.warnings["mixed_basis"] == 0


def test_a_whole_year_that_was_changed_again_later_is_not_used() -> None:
    # It adds up, but it is not the company's latest word about the year.
    whole: dict[str, Any] = {
        "Q1": 200 * M,
        "Q2": 200 * M,
        "Q3": 200 * M,
        "Q4": 200 * M,
        "FY": 800 * M,
    }
    facts = [
        *printed(ACC["FY"], FILED["FY"], **whole),
        *printed(ACC["LATER"], LATER, FY=500 * M),
    ]

    result = resolve(facts)

    assert values_of(result) == {**whole, "FY": 500 * M}
    assert all(r.mixed_basis for r in result.rows) and result.warnings["mixed_basis"] == 1


def test_a_fourth_quarter_older_than_the_figures_around_it_is_their_difference() -> None:
    # McDonald's: the year and the nine months were revised, the fourth quarter was not.
    facts = [
        *printed(ACC["FY"], FILED["FY"], Q1=500 * M, Q2=530 * M, Q3=540 * M, Q4=534 * M),
        *printed(ACC["FY"], FILED["FY"], M9=1570 * M, FY=2104 * M),
        *printed(ACC["LATER"], LATER, Q1=504 * M, Q2=534 * M, Q3=555 * M, M9=1593 * M, FY=2136 * M),
    ]

    result = resolve(facts)
    rows = by_period(result)

    assert rows["Q4"].value == 543 * M and rows["Q4"].derivation == "fy_minus_9m"
    assert rows["Q4"].restated and rows["Q4"].source_accession == ACC["LATER"]
    assert rows["Q1"].derivation == "reported" and result.warnings["mixed_basis"] == 0


def test_a_first_quarter_older_than_the_figures_around_it_is_their_difference() -> None:
    # Merck: the six months and the second quarter were printed again, the first quarter was not.
    facts = [
        *printed(ACC["Q1"], FILED["Q1"], Q1=2209 * M),
        *printed(ACC["FY"], FILED["FY"], FY=13558 * M),
        *printed(ACC["LATER"], LATER, Q2=2085 * M, M6=4260 * M, Q3=3300 * M, Q4=5837 * M),
        *printed(ACC["LATER"], LATER, FY=13397 * M),
    ]

    first = by_period(resolve(facts))["Q1"]

    assert first.value == 2175 * M and first.derivation == "ytd_difference"
    assert (first.period_start, first.period_end) == (START, Q1)


def test_a_year_older_than_its_four_quarters_is_their_sum() -> None:
    # General Electric's costs: the later 10-K prints the quarters again and not the year.
    facts = [
        *printed(ACC["FY"], FILED["FY"], Q1=150 * M, Q2=150 * M, Q3=150 * M, Q4=154 * M),
        *printed(ACC["FY"], FILED["FY"], FY=604 * M),
        *printed(ACC["LATER"], LATER, Q1=140 * M, Q2=141 * M, Q3=142 * M, Q4=155 * M),
    ]

    result = resolve(facts)
    year = by_period(result)["FY"]

    assert year.value == 578 * M and year.derivation == "sum_of_quarters"
    assert year.source_accession == ACC["LATER"] and len(year.source_fact_ids) == 4
    assert (year.period_start, year.period_end, year.restated) == (START, FY, True)
    assert result.warnings["mixed_basis"] == 0


def test_quarters_under_another_concept_are_not_summed_into_the_year() -> None:
    facts = [
        *printed(ACC["FY"], FILED["FY"], "SalesRevenueNet", FY=604 * M),
        *printed(ACC["LATER"], LATER, Q1=140 * M, Q2=141 * M, Q3=142 * M, Q4=155 * M),
    ]

    rows = by_period(resolve(facts))

    assert rows["FY"].value == 604 * M and rows["FY"].derivation == "reported"
    assert all(r.mixed_basis for r in rows.values())


def test_a_year_restated_alone_is_kept_and_marked_with_its_quarters() -> None:
    # General Electric's revenue: nothing on the new basis adds up to the new year.
    facts = [
        *printed(ACC["FY"], FILED["FY"], Q1=170 * M, Q2=180 * M, Q3=190 * M, Q4=200 * M),
        *printed(ACC["FY"], FILED["FY"], FY=740 * M),
        *printed(ACC["LATER"], LATER, FY=565 * M),
    ]

    result = resolve(facts)
    rows = by_period(result)

    assert rows["FY"].value == 565 * M and rows["Q4"].value == 200 * M
    assert all(r.mixed_basis for r in rows.values()) and result.warnings["mixed_basis"] == 1


def test_a_year_that_adds_up_is_not_touched_or_marked() -> None:
    result = resolve(full_year(scale=M))

    assert values_of(result)["Q4"] == 150 * M
    assert not any(r.mixed_basis for r in result.rows) and result.warnings["mixed_basis"] == 0


def dividends(year: str | None, **quarters: str) -> list[Fact]:
    values: dict[str, int | str] = {**quarters, **({"FY": year} if year else {})}
    return printed(ACC["FY"], FILED["FY"], DPS, "USD/shares", **values)


def test_a_refused_year_is_the_sum_of_the_four_quarters_beside_it() -> None:
    # Visa: 0.25 a quarter, and 0.25 for the year.
    rows, result = dividend_rows(dividends("0.25", Q1="0.25", Q2="0.25", Q3="0.25", Q4="0.25"))

    assert rows["FY"].value == Decimal("1.00") and rows["FY"].derivation == "sum_of_quarters"
    assert result.warnings["cumulative_refused"] == 1  # the figure of the filing stays refused


def test_a_refused_year_comes_back_with_the_filing_whose_quarters_fit_it() -> None:
    # NextEra: a later 10-Q tags the new dividend as the old fourth quarter.
    later = printed(ACC["LATER"], LATER, DPS, "USD/shares", Q4="0.35")
    whole = dividends("1.25", Q1="0.3125", Q2="0.3125", Q3="0.3125", Q4="0.3125")

    rows, result = dividend_rows([*whole, *later])

    assert rows["FY"].value == Decimal("1.25") and rows["Q4"].value == Decimal("0.3125")
    assert {r.derivation for r in rows.values()} == {"reported"}
    assert result.cumulative_refusals == [] and result.warnings["cumulative_refused"] == 0


def years_of_rates(*with_quarters: int) -> tuple[list[FilingRow], list[Fact]]:
    """Fiscal 2021 to 2024, each tagged with one quarter's dividend; only some have the quarters."""
    rows, facts = [], []
    for year in range(2021, 2025):
        ends = [date(year, 3, 31), date(year, 6, 30), date(year, 9, 30), date(year, 12, 31)]
        starts = [date(year, 1, 1), *(end + timedelta(days=1) for end in ends[:3])]
        for number, (start, end) in enumerate(zip(starts, ends, strict=True), start=1):
            period, form = ("FY", "10-K") if number == 4 else (f"Q{number}", "10-Q")
            accession, filed = f"0000000001-{year % 100}-00001{number}", end + timedelta(days=30)
            rows.append(FilingRow(accession, form, filed, end, year, period))
            about = (accession, filed, "USD/shares")
            if year in with_quarters and number < 4:
                facts.append(fact(DPS, start, end, "0.25", *about, form=form))
            if number == 4:
                facts.append(fact(DPS, starts[0], end, "0.25", *about, form=form))
    return rows, facts


def test_after_two_years_that_are_a_quarters_rate_a_year_alone_is_not_believed() -> None:
    # Visa's 0.32 for fiscal 2021, which has no quarters to compare it with.
    rows, facts = years_of_rates(2022, 2023)

    result = resolve(facts, concept_map(dps=PER_SHARE_DIVIDEND), rows)

    assert [r for r in result.rows if r.fiscal_period == "FY"] == []
    assert result.warnings["quarterly_rate_refused"] == 2  # 2021 and 2024


def test_one_such_year_says_nothing_about_the_others() -> None:
    rows, facts = years_of_rates(2022)

    result = resolve(facts, concept_map(dps=PER_SHARE_DIVIDEND), rows)

    years = [r.fiscal_year for r in result.rows if r.fiscal_period == "FY"]
    assert years == [2021, 2023, 2024] and result.warnings["quarterly_rate_refused"] == 0


# --------------------------------------------------------------------------------------
# Share counts filed in thousands or millions (spec 6.13)
# --------------------------------------------------------------------------------------


def resolved(metric: str, value: str, year: int = 2024, period: str = "FY") -> ResolvedRow:
    return ResolvedRow(
        metric=metric,
        fiscal_year=year,
        fiscal_period=period,
        period_start=date(year, 1, 1),
        period_end=date(year, 12, 31),
        value=Decimal(value),
        unit="shares" if metric == "diluted_shares" else "USD",
        source_concept="us-gaap:Any",
        source_accession=ACC["FY"],
        source_fact_ids=(1,),
        derivation="reported",
        restated=False,
    )


def shares(*rows: ResolvedRow) -> tuple[list[tuple[Any, Any]], Counter[str]]:
    warnings: Counter[str] = Counter()
    done = with_share_scale(list(rows), warnings)
    return [(r.value, r.unit_scale) for r in done if r.metric == "diluted_shares"], warnings


@pytest.mark.parametrize(
    ("filed", "income", "eps", "count", "scale"),
    [
        ("751.8", "7545200000", "10.04", 751_800_000, 1_000_000),  # McDonald's, 2021
        ("1123536", "7189000000", "6.40", 1_123_536_000, 1_000),  # ConocoPhillips, 2019
        ("751800000", "7545200000", "10.04", 751_800_000, 1),  # in shares, as it should be
    ],
)
def test_a_share_count_in_thousands_or_millions_is_moved_to_shares_if_eps_proves_it(
    filed: str, income: str, eps: str, count: int, scale: int
) -> None:
    done, warnings = shares(
        resolved("diluted_shares", filed),
        resolved("net_income", income),
        resolved("eps_diluted", eps),
    )

    assert done == [(count, scale)] and warnings["share_count_rescaled"] == (scale != 1)


@pytest.mark.parametrize(
    ("later", "restated"), [("751.8", False), ("751800", False), ("700.1", True)]
)
def test_the_same_share_count_at_another_scale_is_no_restatement(
    later: str, restated: bool
) -> None:
    def count(value: str, accession: str, filed: date) -> Fact:
        return fact("Shares", START, FY, value, accession, filed, unit="shares")

    facts = [count("751800000", ACC["FY"], FILED["FY"]), count(later, ACC["LATER"], LATER)]

    pick = latest(identified(*facts), unit="shares")

    assert pick.value == Decimal(later) and pick.restated is restated


def test_a_small_share_count_that_eps_does_not_prove_stays() -> None:
    # Income / EPS is 500 million, and no scale makes 751.8 that.
    done, _ = shares(
        resolved("diluted_shares", "751.8"),
        resolved("net_income", "5000000000"),
        resolved("eps_diluted", "10"),
    )

    assert done == [(Decimal("751.8"), 1)]


def test_without_eps_the_proved_year_beside_it_decides() -> None:
    # ConocoPhillips, 2018: no EPS in the data, but 2019 is proved and has about as many shares.
    proved = (
        resolved("diluted_shares", "1123536", 2019),
        resolved("net_income", "7189000000", 2019),
        resolved("eps_diluted", "6.40", 2019),
    )

    near, warnings = shares(resolved("diluted_shares", "1175538", 2018), *proved)
    far, _ = shares(resolved("diluted_shares", "2175538", 2018), *proved)
    alone, _ = shares(resolved("diluted_shares", "1175538", 2018))

    assert near[0] == (1_175_538_000, 1_000) and warnings["share_count_rescaled"] == 2
    assert far[0] == (2_175_538, 1) and alone == [(1_175_538, 1)]
