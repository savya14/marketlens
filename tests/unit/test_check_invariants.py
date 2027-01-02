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
    assert "balance-sheet metrics with a stored Q4 row: 0" in report


def series(ticker: str, metric_name: str, values: list[int]) -> list[Row]:
    return [
        (ticker, metric_name, 2020 + i, "FY", Decimal(v), "reported") for i, v in enumerate(values)
    ]


def test_three_round_dollar_values_make_a_series_worth_reading() -> None:
    rows = series("AAA", "revenue", [100 * M, 200 * M, 300 * M, 123 * M])

    assert script.rounded_series(rows, CONCEPT_MAP) == [("AAA", "revenue", 3, 4)]


def test_two_round_values_zeros_per_share_figures_and_share_counts_are_not_flagged() -> None:
    rows = [
        *series("AAA", "revenue", [100 * M, 200 * M, 123 * M, 0, 0, 0]),
        *series("BBB", "eps", [100 * M, 200 * M, 300 * M]),  # per share: skipped
        *series("CCC", "avg_shares", [100 * M, 200 * M, 300 * M]),  # share count: skipped
        *series("DDD", "assets", [100 * M, 200 * M + 1, 300 * M + 5_000_000]),
    ]

    assert script.rounded_series(rows, CONCEPT_MAP) == []


def test_a_flagged_series_nobody_has_read_is_unread_and_a_read_one_is_not() -> None:
    rows = series("AAA", "revenue", [100 * M, 200 * M, 300 * M])
    rows += series("PG", "revenue", [100 * M, 200 * M, 300 * M])  # PG's R&D is read, not revenue

    assert script.unread_rounded(rows, CONCEPT_MAP) == [("AAA", "revenue"), ("PG", "revenue")]
    read = [("VZ", "net_income"), ("PG", "rnd_expense")]
    assert all(key in script.READ_ROUNDED for key in read)


def test_the_report_says_who_read_each_flagged_series_and_what_is_new() -> None:
    rows = series("AAA", "revenue", [100 * M, 200 * M, 300 * M])

    report = script.report(rows, CONCEPT_MAP)

    assert "dollar series with 3+ values that are multiples of 100 M: 1" in report
    assert "AAA    revenue              3 of 3 values: NEW: not read yet" in report


# --------------------------------------------------------------------------------------
# Share counts at the wrong scale
# --------------------------------------------------------------------------------------

SHARES = ConceptMap.model_validate(
    {
        "version": 1,
        "metrics": {
            "net_income": metric("flow", "USD", "us-gaap:NetIncomeLoss"),
            "eps_diluted": metric("flow", "USD/shares", "us-gaap:EarningsPerShareDiluted", False),
            "diluted_shares": metric("flow", "shares", "us-gaap:WeightedAverageShares", False),
        },
    }
)


def count(
    year: int, shares: str, income: str = "7545200000", eps: str | None = "10.04"
) -> list[Row]:
    figures = {"diluted_shares": shares, "net_income": income, "eps_diluted": eps}
    return [
        ("MCD", name, year, "FY", Decimal(value), "reported")
        for name, value in figures.items()
        if value is not None
    ]


def test_a_share_count_in_millions_is_found_even_if_most_of_them_are() -> None:
    rows = [*count(2020, "750100000"), *count(2021, "751.8"), *count(2022, "741.3")]

    assert script.wrong_scales(rows, SHARES) == [
        ("MCD", "diluted_shares", 2021, "FY"),
        ("MCD", "diluted_shares", 2022, "FY"),
    ]
    assert "share counts at the wrong scale: 2" in script.report(rows, SHARES)


def test_without_eps_a_share_count_is_held_against_the_companys_others() -> None:
    right = [*count(2019, "1123536000", eps=None), *count(2020, "1084600000", eps=None)]

    assert script.wrong_scales(right, SHARES) == []
    assert script.wrong_scales([*right, *count(2018, "1175538", eps=None)], SHARES) == [
        ("MCD", "diluted_shares", 2018, "FY")
    ]


def test_a_year_with_hardly_any_profit_is_no_wrong_scale() -> None:
    # General Electric, 2022: income / EPS is six times as many shares as there were.
    assert script.wrong_scales(count(2022, "1096000000", "336000000", "0.05"), SHARES) == []
