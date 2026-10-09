"""scripts/check_invariants.py: quarters add up to the year, on rows made by hand."""

from decimal import Decimal
from typing import Any

from marketlens.ingestion.metrics import ConceptMap
from tests.helpers import load_script

script = load_script("check_invariants")


def metric(kind: str, unit: str, concept: str, additive: bool = True) -> dict[str, Any]:
    return {"label": "m", "kind": kind, "unit": unit, "additive": additive, "concepts": [concept]}


CONCEPT_MAP = ConceptMap.model_validate(
    {
        "version": 1,
        "metrics": {
            "revenue": metric("flow", "USD", "us-gaap:Revenues"),
            "eps": metric("flow", "USD/shares", "us-gaap:EarningsPerShareDiluted"),
            "avg_shares": metric("flow", "shares", "us-gaap:WeightedAverageShares", False),
            "assets": metric("stock", "USD", "us-gaap:Assets"),
        },
    }
)

Row = tuple[str, str, int, str, Decimal, str]


def year(
    ticker: str,
    metric_name: str,
    quarters: list[int | str],
    fy: int | str,
    derived_q4: bool = False,
) -> list[Row]:
    rows: list[Row] = [
        (ticker, metric_name, 2024, p, Decimal(v), "reported")
        for p, v in zip(("Q1", "Q2", "Q3", "Q4"), quarters, strict=True)
    ]
    if derived_q4:
        last = rows[3]
        rows[3] = (*last[:5], "fy_minus_9m")
    return [*rows, (ticker, metric_name, 2024, "FY", Decimal(fy), "reported")]


M = 1_000_000


def test_four_quarters_that_add_up_to_the_year_pass() -> None:
    rows = year("AAA", "revenue", [100 * M, 110 * M, 120 * M, 130 * M], 460 * M)

    checked, failures = script.sum_failures(rows, CONCEPT_MAP, only_reported=True)

    assert (checked, failures) == (1, [])


def test_quarters_far_from_the_year_fail_and_a_few_millions_do_not() -> None:
    far = year("AAA", "revenue", [100 * M, 110 * M, 120 * M, 130 * M], 400 * M)
    near = year("BBB", "revenue", [100 * M, 110 * M, 120 * M, 130 * M], 460 * M + 2 * M)

    _, failures = script.sum_failures(far + near, CONCEPT_MAP, only_reported=True)

    assert [(f[0], f[3]) for f in failures] == [("AAA", Decimal(60 * M))]


def test_per_share_flows_use_a_cents_tolerance() -> None:
    ok = year("AAA", "eps", [1, 1, 1, 1], "4.04")
    off = year("BBB", "eps", [1, 1, 1, 1], "3.5")

    _, failures = script.sum_failures(ok + off, CONCEPT_MAP, only_reported=False)

    assert [f[0] for f in failures] == ["BBB"]


def test_derived_quarters_are_left_out_of_the_reported_only_check() -> None:
    rows = year("AAA", "revenue", [100 * M, 110 * M, 120 * M, 130 * M], 400 * M, derived_q4=True)

    assert script.sum_failures(rows, CONCEPT_MAP, only_reported=True) == (0, [])
    checked, failures = script.sum_failures(rows, CONCEPT_MAP, only_reported=False)
    assert checked == 1 and len(failures) == 1


def test_weighted_and_balance_sheet_metrics_are_not_summed() -> None:
    rows = year("AAA", "avg_shares", [10, 20, 30, 40], 99) + year("AAA", "assets", [1, 2, 3, 4], 99)

    assert script.sum_failures(rows, CONCEPT_MAP, only_reported=False) == (0, [])


def test_a_year_without_all_four_quarters_is_not_checked() -> None:
    rows = [r for r in year("AAA", "revenue", [1, 2, 3, 4], 100 * M) if r[3] != "Q2"]

    assert script.sum_failures(rows, CONCEPT_MAP, only_reported=False) == (0, [])


def test_a_stored_fourth_quarter_of_a_balance_sheet_figure_is_counted() -> None:
    rows = [
        ("AAA", "assets", 2024, "Q3", Decimal(1), "reported"),
        ("AAA", "assets", 2024, "Q4", Decimal(1), "reported"),
        ("AAA", "revenue", 2024, "Q4", Decimal(1), "reported"),
    ]

    assert script.stock_fourth_quarters(rows, CONCEPT_MAP) == 1


def test_the_report_lists_every_failure_and_the_balance_sheet_line() -> None:
    rows = year("AAA", "revenue", [100 * M, 110 * M, 120 * M, 130 * M], 400 * M)
    rows += year("BBB", "eps", [1, 1, 1, 1], "3.5")

    report = script.report(rows, CONCEPT_MAP)

    assert "all four quarters reported (none derived): 2 company-years checked, 2 fail" in report
    assert (
        "AAA    revenue              fiscal 2024: quarters minus year +60.0 M (+15.0% of the year)"
        in report
    )
    assert (
        "BBB    eps                  fiscal 2024: quarters minus year +0.5000 (year 3.5000)"
        in report
    )
    assert report.endswith("balance-sheet metrics with a stored Q4 row: 0")
