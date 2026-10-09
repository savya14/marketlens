"""Stock splits (spec xbrl-facts.md 6.11): the table, and moving per-share and share figures."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from marketlens.ingestion.metrics import (
    IdentifiedFact,
    Split,
    SplitsError,
    SplitTable,
    build_calendar,
    final_run_start,
    latest,
    load_splits,
    on_current_basis,
    resolve_company,
)
from tests.helpers import ROOT
from tests.unit.test_metrics import (
    ACC,
    FILED,
    FY,
    Q1,
    Q3,
    START,
    concept_map,
    fact,
    filings,
    identified,
)

EPS = {"label": "EPS", "kind": "flow", "unit": "USD/shares", "additive": False,
       "concepts": ["us-gaap:EarningsPerShareDiluted"]}  # fmt: skip
SHARES = {"label": "Shares", "kind": "flow", "unit": "shares", "additive": False,
          "concepts": ["us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding"]}  # fmt: skip
DIVIDENDS = {"label": "Dividends", "kind": "flow", "unit": "USD/shares",
             "concepts": ["us-gaap:CommonStockDividendsPerShareDeclared"]}  # fmt: skip
CMAP = concept_map(eps_diluted=EPS, diluted_shares=SHARES, dividends_per_share=DIVIDENDS)


def split(ex_date: date, ratio: str, ticker: str = "TEST") -> Split:
    return Split(ticker=ticker, ex_date=ex_date, ratio=ratio, accession="0000000001-24-000009")


def table(*splits: Split) -> SplitTable:
    return SplitTable(splits=splits)


def resolve(facts: list[Any], splits: SplitTable | None, ticker: str = "TEST") -> Any:
    # A revenue fact for the year gives the calendar its start, so the quarters can be placed.
    stored = identified(fact("Revenues", START, FY, 1), *facts)
    return resolve_company(ticker, stored, build_calendar(filings(), stored), CMAP, splits)


def row(result: Any, metric: str, period: str) -> Any:
    (found,) = [r for r in result.rows if (r.metric, r.fiscal_period) == (metric, period)]
    return found


def per_share(
    concept: str, end: date, value: str, accn: str, filed: date, start: date = START
) -> Any:
    return fact(concept, start, end, value, accn, filed, unit="USD/shares")


def count(concept: str, end: date, value: int, accn: str, filed: date, start: date = START) -> Any:
    return fact(concept, start, end, value, accn, filed, unit="shares")


EPS_CONCEPT = "EarningsPerShareDiluted"
SHARES_CONCEPT = "WeightedAverageNumberOfDilutedSharesOutstanding"

# --------------------------------------------------------------------------------------
# The table
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ratio", "multiplier"),
    [
        ("4:1", Decimal(4)),
        ("20:1", Decimal(20)),
        ("1:8", Decimal("0.125")),
        ("3:2", Decimal("1.5")),
    ],
)
def test_a_ratio_is_new_shares_over_old(ratio: str, multiplier: Decimal) -> None:
    assert split(date(2024, 1, 1), ratio).multiplier == multiplier


@pytest.mark.parametrize("ratio", ["4", "4:", "0:1", "4:0", "1:1", "2:2", "a:b", "-4:1", "4.5:1"])
def test_a_ratio_must_be_two_different_positive_whole_numbers(ratio: str) -> None:
    with pytest.raises(ValidationError):
        split(date(2024, 1, 1), ratio)


def test_a_company_cannot_split_twice_on_one_day() -> None:
    with pytest.raises(ValidationError):
        table(split(date(2024, 1, 1), "2:1"), split(date(2024, 1, 1), "3:1"))


def test_the_factor_counts_splits_with_an_ex_date_after_the_filing_only() -> None:
    splits = table(
        split(date(2021, 7, 20), "4:1", "NVDA"),
        split(date(2024, 6, 10), "10:1", "NVDA"),
        split(date(2022, 6, 6), "20:1", "AMZN"),
    )

    assert splits.factor_after("NVDA", date(2021, 7, 19)) == 40  # both are still to come
    assert splits.factor_after("NVDA", date(2021, 7, 20)) == 10  # filed on an ex-date: already new
    assert splits.factor_after("NVDA", date(2024, 6, 9)) == 10
    assert splits.factor_after("NVDA", date(2024, 6, 10)) == 1
    assert splits.factor_after("AMZN", date(2021, 1, 1)) == 20
    assert splits.factor_after("MSFT", date(2000, 1, 1)) == 1  # no splits listed


def test_a_reverse_split_has_a_factor_below_one() -> None:
    assert table(split(date(2021, 8, 2), "1:8", "GE")).factor_after("GE", date(2021, 7, 27)) == (
        Decimal("0.125")
    )


def test_share_counts_are_multiplied_and_per_share_figures_divided() -> None:
    assert on_current_basis(Decimal(100), "shares", Decimal(4)) == 400
    assert on_current_basis(Decimal("4.00"), "USD/shares", Decimal(4)) == 1
    assert on_current_basis(Decimal(800), "shares", Decimal("0.125")) == 100
    assert on_current_basis(Decimal("0.64"), "USD/shares", Decimal("0.125")) == Decimal("5.12")
    assert on_current_basis(Decimal(500), "USD", Decimal(4)) == 500  # money is not per share


def test_the_shipped_table_loads_and_names_universe_companies_and_filings() -> None:
    splits = load_splits(ROOT / "config" / "splits.yaml")
    universe = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text())["companies"]
    tickers = {c["ticker"] for c in universe}

    assert len(splits.splits) == 14 and {s.ticker for s in splits.splits} <= tickers
    assert all(date(2018, 1, 1) <= s.ex_date <= date(2026, 12, 31) for s in splits.splits)
    assert all(len(s.accession) == 20 for s in splits.splits)
    assert [s for s in splits.splits if s.multiplier < 1] == [
        split(date(2021, 8, 2), "1:8", "GE")
    ] or ([(s.ticker, s.ratio) for s in splits.splits if s.multiplier < 1] == [("GE", "1:8")])


def test_a_missing_or_broken_table_is_a_named_error(tmp_path: Path) -> None:
    broken = tmp_path / "s.yaml"
    for content, message in [
        ("splits: [", "not valid YAML"),
        (
            "splits: [{ticker: A, ex_date: 2024-01-01, ratio: '1:1', accession: x}]",
            "splits.0.ratio",
        ),
        ("splits: [{ticker: A}]", "splits.0"),
        ("other: 1", "other"),
    ]:
        broken.write_text(content)
        with pytest.raises(SplitsError, match=message):
            load_splits(broken)
    with pytest.raises(SplitsError, match="not found"):
        load_splits(tmp_path / "missing.yaml")


# --------------------------------------------------------------------------------------
# Moving the resolved values
# --------------------------------------------------------------------------------------

EX = date(2024, 9, 1)  # after the third quarter's filing, before the 10-K's
FOUR_FOR_ONE = table(split(EX, "4:1"))


def quarters_before_and_year_after(concept: str, kind: str = "eps") -> list[Any]:
    make = per_share if kind == "eps" else count
    values: list[Any] = ["4.00", "4.40", "4.80", "1.80"] if kind == "eps" else [100, 110, 120, 450]
    return [
        make(concept, Q1, values[0], ACC["Q1"], FILED["Q1"]),
        make(concept, Q3, values[2], ACC["Q3"], FILED["Q3"], date(2024, 3, 31)),
        make(concept, FY, values[3], ACC["FY"], FILED["FY"]),
    ]


def test_earlier_per_share_figures_are_divided_by_a_forward_split_and_later_ones_are_left() -> None:
    result = resolve(quarters_before_and_year_after(EPS_CONCEPT), FOUR_FOR_ONE)

    q1, fy = row(result, "eps_diluted", "Q1"), row(result, "eps_diluted", "FY")
    assert (q1.value, q1.split_factor, q1.source_accession) == (Decimal(1), 4, ACC["Q1"])
    assert (fy.value, fy.split_factor) == (Decimal("1.80"), 1)
    assert row(result, "eps_diluted", "Q3").value == Decimal("1.2")


def test_earlier_share_counts_are_multiplied_by_a_forward_split() -> None:
    result = resolve(quarters_before_and_year_after(SHARES_CONCEPT, "shares"), FOUR_FOR_ONE)

    assert row(result, "diluted_shares", "Q1").value == 400
    assert row(result, "diluted_shares", "FY").value == 450


def test_a_reverse_split_multiplies_per_share_figures_and_divides_share_counts() -> None:
    reverse = table(split(EX, "1:8"))
    eps = resolve(quarters_before_and_year_after(EPS_CONCEPT), reverse)
    shares = resolve(quarters_before_and_year_after(SHARES_CONCEPT, "shares"), reverse)

    assert row(eps, "eps_diluted", "Q1").value == 32 and row(
        eps, "eps_diluted", "Q1"
    ).split_factor == (Decimal("0.125"))
    assert row(shares, "diluted_shares", "Q1").value == Decimal("12.5")


def test_without_a_table_or_for_another_company_nothing_moves() -> None:
    facts = quarters_before_and_year_after(EPS_CONCEPT)

    for splits, ticker in [(None, "TEST"), (FOUR_FOR_ONE, "OTHER")]:
        result = resolve(facts, splits, ticker)
        assert row(result, "eps_diluted", "Q1").value == Decimal("4.00")
        assert {r.split_factor for r in result.rows} == {1}


def test_the_factor_follows_the_filing_date_not_the_period_end() -> None:
    # The first quarter ended 2023-12-30 and was filed 2024-02-01. A split between the two
    # (2024-01-15) is already in the 10-Q's own figure; one after the filing is not.
    facts = [per_share(EPS_CONCEPT, Q1, "4.00", ACC["Q1"], FILED["Q1"])]

    already = resolve(facts, table(split(date(2024, 1, 15), "4:1")))
    to_come = resolve(facts, table(split(date(2024, 2, 2), "4:1")))

    assert row(already, "eps_diluted", "Q1").value == Decimal("4.00")
    assert row(to_come, "eps_diluted", "Q1").value == Decimal(1)


def test_the_factor_is_keyed_on_the_first_filing_of_the_final_run_of_equal_values() -> None:
    # The same raw figure in a 10-Q (2024-02-01) and in a filing after the split (2025-02-01): the
    # later one repeats the old basis, so the number was first printed before the split.
    facts = [
        per_share(EPS_CONCEPT, Q1, "4.00", ACC["Q1"], FILED["Q1"]),
        per_share(EPS_CONCEPT, Q1, "4.00", ACC["LATER"], date(2025, 2, 1)),
    ]

    assert row(resolve(facts, FOUR_FOR_ONE), "eps_diluted", "Q1").value == Decimal(1)


def test_a_later_filing_that_restates_at_the_new_basis_ends_the_run_so_nothing_is_moved() -> None:
    facts = [
        per_share(EPS_CONCEPT, Q1, "4.00", ACC["Q1"], FILED["Q1"]),
        per_share(EPS_CONCEPT, Q1, "1.00", ACC["LATER"], date(2025, 2, 1)),
    ]

    q1 = row(resolve(facts, FOUR_FOR_ONE), "eps_diluted", "Q1")

    assert (q1.value, q1.split_factor, q1.source_accession) == (Decimal(1), 1, ACC["LATER"])


def test_the_final_run_starts_after_the_last_change_of_raw_value() -> None:
    def stored(value: int, day: int) -> IdentifiedFact:
        return IdentifiedFact(day, fact("A", START, FY, value, filed=date(2024, 1, day)))

    assert final_run_start([stored(5, 1)]) == 0
    assert final_run_start([stored(5, 1), stored(5, 2), stored(5, 3)]) == 0
    assert final_run_start([stored(4, 1), stored(5, 2), stored(5, 3)]) == 1
    assert final_run_start([stored(5, 1), stored(4, 2), stored(5, 3)]) == 2


def test_latest_without_a_split_function_leaves_the_value_alone() -> None:
    candidates = [IdentifiedFact(1, per_share(EPS_CONCEPT, FY, "4.00", ACC["FY"], FILED["FY"]))]

    pick = latest(candidates, None, "USD/shares")

    assert (pick.value, pick.factor) == (Decimal("4.00"), Decimal(1))


def test_a_derived_fourth_quarter_differences_figures_moved_to_the_same_basis() -> None:
    # Dividends per share: nine months 0.30 before a 4-for-1 split, the year 0.10 after it.
    # Unmoved, 0.10 - 0.30 would be -0.20 for the fourth quarter.
    facts = [
        per_share("CommonStockDividendsPerShareDeclared", Q3, "0.30", ACC["Q3"], FILED["Q3"]),
        per_share("CommonStockDividendsPerShareDeclared", FY, "0.10", ACC["FY"], FILED["FY"]),
    ]

    q4 = row(resolve(facts, FOUR_FOR_ONE), "dividends_per_share", "Q4")

    assert (q4.value, q4.derivation) == (Decimal("0.025"), "fy_minus_9m")
    assert q4.split_factor == 1  # the later figure's
    assert row(resolve(facts, None), "dividends_per_share", "Q4").value == Decimal("-0.20")


def test_two_concepts_on_different_bases_are_compared_on_the_same_one() -> None:
    cmap = concept_map(eps_diluted={**EPS, "concepts": [
        "us-gaap:EarningsPerShareDiluted", "us-gaap:EarningsPerShareBasic"]})  # fmt: skip
    facts = [
        per_share(EPS_CONCEPT, Q1, "4.00", ACC["Q1"], FILED["Q1"]),
        per_share("EarningsPerShareBasic", Q1, "1.00", ACC["LATER"], date(2025, 2, 1)),
    ]
    stored = identified(*facts)

    result = resolve_company("TEST", stored, build_calendar(filings(), stored), cmap, FOUR_FOR_ONE)

    assert "concept_conflict" not in result.warnings


def test_a_money_figure_records_no_factor_though_its_company_split() -> None:
    result = resolve(
        [fact("Revenues", START, Q1, 100, ACC["Q1"], FILED["Q1"], unit="USD")], FOUR_FOR_ONE
    )

    assert {(r.metric, r.value, r.split_factor) for r in result.rows} >= {("revenue", 100, 1)}


# --------------------------------------------------------------------------------------
# Restatements and splits (6.5, 6.11)
# --------------------------------------------------------------------------------------


def stored_eps(value: str, filed: date, accn: str, unit: str = "USD/shares") -> IdentifiedFact:
    return IdentifiedFact(
        int(filed.strftime("%j")), fact("A", START, FY, value, accn, filed, unit=unit)
    )


def factor_for(table_: SplitTable) -> Any:
    return lambda filed: table_.factor_after("TEST", filed)


def test_a_split_is_not_a_restatement_and_the_citation_is_the_filing_at_the_new_basis() -> None:
    pick = latest(
        [
            stored_eps("4.00", date(2024, 2, 1), "0000000001-24-000001"),
            stored_eps("1.00", date(2025, 2, 1), "0000000001-25-000001"),
        ],
        factor_for(FOUR_FOR_ONE),
        "USD/shares",
    )

    assert not pick.restated and pick.value == Decimal(1) and pick.factor == 1
    assert pick.stored.fact.accession_no == "0000000001-25-000001"  # it prints the 1.00 we show


def test_a_real_revision_across_a_split_is_still_a_restatement() -> None:
    pick = latest(
        [
            stored_eps("4.00", date(2024, 2, 1), "0000000001-24-000001"),
            stored_eps("1.30", date(2025, 2, 1), "0000000001-25-000001"),  # 1.00 + 30%
        ],
        factor_for(FOUR_FOR_ONE),
        "USD/shares",
    )

    assert pick.restated and pick.value == Decimal("1.30")


def test_the_rounding_of_a_split_figure_is_not_a_restatement() -> None:
    ten = table(split(date(2024, 6, 10), "10:1"))
    rounding = latest(
        [
            stored_eps("1.74", date(2024, 2, 1), "0000000001-24-000001"),
            stored_eps("0.17", date(2025, 2, 1), "0000000001-25-000001"),  # 0.174 printed to cents
        ],
        factor_for(ten),
        "USD/shares",
    )
    revised = latest(
        [
            stored_eps("1.74", date(2024, 2, 1), "0000000001-24-000001"),
            stored_eps("0.21", date(2025, 2, 1), "0000000001-25-000001"),
        ],
        factor_for(ten),
        "USD/shares",
    )

    assert not rounding.restated
    assert revised.restated


def test_a_reverse_split_widens_the_rounding_by_the_factor() -> None:
    reverse = table(split(EX, "1:8"))
    # 0.175 printed as 0.17 (or 0.18); eight times it is 1.40, printed after the split as 1.40.
    rounding = latest(
        [
            stored_eps("0.17", date(2024, 2, 1), "0000000001-24-000001"),
            stored_eps("1.40", date(2025, 2, 1), "0000000001-25-000001"),
        ],
        factor_for(reverse),
        "USD/shares",
    )

    assert not rounding.restated and rounding.value == Decimal("1.40")


def test_share_counts_across_a_split_are_compared_on_one_basis_too() -> None:
    same = latest(
        [
            stored_eps("100000000", date(2024, 2, 1), "0000000001-24-000001", "shares"),
            stored_eps("400000000", date(2025, 2, 1), "0000000001-25-000001", "shares"),
        ],
        factor_for(FOUR_FOR_ONE),
        "shares",
    )
    moved = latest(
        [
            stored_eps("100000000", date(2024, 2, 1), "0000000001-24-000001", "shares"),
            stored_eps("460000000", date(2025, 2, 1), "0000000001-25-000001", "shares"),
        ],
        factor_for(FOUR_FOR_ONE),
        "shares",
    )

    assert not same.restated and moved.restated


def test_a_value_unchanged_through_a_split_date_is_moved_and_cited_to_its_first_print() -> None:
    pick = latest(
        [
            stored_eps("4.00", date(2024, 2, 1), "0000000001-24-000001"),
            stored_eps("4.00", date(2025, 2, 1), "0000000001-25-000001"),  # the old basis again
        ],
        factor_for(FOUR_FOR_ONE),
        "USD/shares",
    )

    assert pick.value == Decimal(1) and pick.factor == 4 and not pick.restated
    assert pick.stored.fact.accession_no == "0000000001-24-000001"


# --------------------------------------------------------------------------------------
# Finding a split the table lacks (the check the refresh runs, 6.11)
# --------------------------------------------------------------------------------------


def nvidia_facts() -> list[IdentifiedFact]:
    from datetime import date as day

    from marketlens.ingestion.xbrl import flatten_company_facts
    from tests.helpers import load_facts_fixture

    flat = flatten_company_facts(load_facts_fixture("NVDA"), ended_on_or_after=day(2017, 1, 1))
    return [IdentifiedFact(i, f) for i, f in enumerate(flat.facts, start=1)]


def test_a_split_in_the_facts_that_the_table_lacks_fails_naming_the_ticker_and_dates() -> None:
    from marketlens.ingestion.xbrl import UnlistedSplitError, check_splits

    facts = nvidia_facts()
    only_the_first = table(split(date(2021, 7, 20), "4:1", "NVDA"))

    with pytest.raises(UnlistedSplitError) as error:
        check_splits("NVDA", facts, only_the_first)

    text = str(error.value)
    assert text.startswith("NVDA: split not in config/splits.yaml: 10x")
    assert "old basis last printed on 2024-05-29" in text and "first on 2024-08-28" in text
    assert "0001045810-24-000264" in text


def test_the_shipped_table_lists_every_split_in_the_nvidia_facts() -> None:
    from marketlens.ingestion.xbrl import check_splits

    check_splits("NVDA", nvidia_facts(), load_splits(ROOT / "config" / "splits.yaml"))


def test_a_company_with_no_split_passes_with_an_empty_table() -> None:
    from marketlens.ingestion.xbrl import check_splits

    plain = [f for f in nvidia_facts() if f.fact.concept == "Revenues"]
    check_splits("NVDA", plain, table())
