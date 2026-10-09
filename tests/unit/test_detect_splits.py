"""scripts/detect_splits.py: finding splits in restated per-share figures, without a database."""

from datetime import date

import pytest

from marketlens.ingestion import metrics as detection
from marketlens.ingestion.metrics import Split, SplitTable
from tests.helpers import load_script

script = load_script("detect_splits")

EPS = "EarningsPerShareDiluted"
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"


def periods_restated_by_a_split(
    ticker: str,
    multiplier: float,
    old_filed: date,
    new_filed: date,
    count: int = 4,
    accession: str = "0000000001-24-000009",
    first_year: int = 2019,
) -> dict[tuple[str, str, date | None, date], list[tuple[date, float, str]]]:
    """`count` periods printed once before and once after a split, per-share and share count."""
    found: dict[tuple[str, str, date | None, date], list[tuple[date, float, str]]] = {}
    for i in range(count):
        end = date(first_year + i, 12, 31)
        concept, before, after = (
            (EPS, 8.0, 8.0 / multiplier) if i % 2 == 0 else (SHARES, 100.0, 100.0 * multiplier)
        )
        found[(ticker, concept, date(end.year, 1, 1), end)] = [
            (old_filed, before, "0000000001-23-000001"),
            (new_filed, after, accession),
        ]
    return found


@pytest.mark.parametrize(
    ("ratio", "is_share_count", "expected"),
    [
        (4.0, True, 4.0),  # shares rose fourfold
        (0.25, False, 4.0),  # EPS fell to a quarter
        (0.125, True, 0.125),  # a 1-for-8 reverse split: shares fell
        (8.0, False, 0.125),  # and EPS rose eightfold
        (1.04, True, None),  # a few percent is a revision, not a split
        (2.95, True, 3.0),  # within 3% of a ratio: rounding
        (3.5, True, None),
    ],
)
def test_a_ratio_between_filings_is_a_split_multiplier_in_either_direction(
    ratio: float, is_share_count: bool, expected: float | None
) -> None:
    found = detection.split_multiplier(ratio, is_share_count)

    assert found == pytest.approx(expected) if expected else found is None


def test_enough_restated_periods_from_one_date_make_a_split() -> None:
    periods = periods_restated_by_a_split("NVDA", 10.0, date(2024, 5, 29), date(2024, 8, 28))

    (split,) = detection.detect(periods)

    assert (split.ticker, split.multiplier, split.events) == ("NVDA", 10.0, 4)
    assert (split.last_old, split.first_new) == (date(2024, 5, 29), date(2024, 8, 28))
    assert split.first_new_accession == "0000000001-24-000009"
    assert split.concepts == (EPS, SHARES)


def test_a_reverse_split_is_found_with_a_multiplier_below_one() -> None:
    periods = periods_restated_by_a_split("GE", 0.125, date(2021, 7, 27), date(2021, 10, 26))

    (split,) = detection.detect(periods)

    assert split.multiplier == pytest.approx(0.125)


def test_fewer_than_three_restated_periods_are_noise() -> None:
    periods = periods_restated_by_a_split("CVX", 2.0, date(2020, 1, 1), date(2020, 4, 1), count=2)

    assert detection.detect(periods) == []


def test_two_splits_of_one_ratio_a_few_years_apart_are_two_splits() -> None:
    first = periods_restated_by_a_split("TSLA", 3.0, date(2019, 1, 1), date(2019, 4, 1))
    second = periods_restated_by_a_split(
        "TSLA", 3.0, date(2024, 1, 1), date(2024, 4, 1), first_year=2025
    )

    found = detection.detect({**first, **second})

    assert [s.first_new.year for s in found] == [2019, 2024]


def test_a_value_that_only_rounds_is_not_an_event() -> None:
    periods: dict[detection.PeriodKey, list[detection.Filed]] = {
        ("X", EPS, date(2020, 1, 1), date(2020, 12, 31)): [
            (date(2021, 2, 1), 1.74, "a"),
            (date(2022, 2, 1), 1.75, "b"),
        ]
    }

    assert detection.restatement_events(periods) == {}


def table(*splits: tuple[str, date, str]) -> SplitTable:
    return SplitTable(
        splits=tuple(
            Split(ticker=t, ex_date=d, ratio=r, accession="0000000001-24-000009")
            for t, d, r in splits
        )
    )


def test_a_table_that_matches_the_facts_has_no_disagreement() -> None:
    periods = periods_restated_by_a_split("NVDA", 10.0, date(2024, 5, 29), date(2024, 8, 28))
    detected = detection.detect(periods)

    assert detection.compare(detected, table(("NVDA", date(2024, 6, 10), "10:1"))) == []
    assert script.report(detected, table(("NVDA", date(2024, 6, 10), "10:1"))).endswith(
        "0 disagreements"
    )


def test_a_split_missing_from_the_table_and_an_unsupported_entry_both_disagree() -> None:
    detected = detection.detect(
        periods_restated_by_a_split("NVDA", 10.0, date(2024, 5, 29), date(2024, 8, 28))
    )

    missing = detection.compare(detected, table())
    unsupported = detection.compare(
        detected, table(("NVDA", date(2024, 6, 10), "10:1"), ("GE", date(2021, 8, 2), "1:8"))
    )

    assert len(missing) == 1 and "not in the table" in missing[0]
    assert len(unsupported) == 1 and "GE 1:8" in unsupported[0] and "no support" in unsupported[0]


def test_an_ex_date_outside_the_window_between_old_and_new_filings_disagrees() -> None:
    detected = detection.detect(
        periods_restated_by_a_split("NVDA", 10.0, date(2024, 5, 29), date(2024, 8, 28))
    )

    early = detection.compare(detected, table(("NVDA", date(2024, 5, 1), "10:1")))
    late = detection.compare(detected, table(("NVDA", date(2024, 9, 1), "10:1")))

    assert any("not between" in p for p in early) and any("not between" in p for p in late)
    assert (
        script.report(detected, table(("NVDA", date(2024, 9, 1), "10:1"))).count("DISAGREES") >= 1
    )


def test_a_listed_split_is_not_unlisted_and_one_with_a_wrong_ex_date_is() -> None:
    detected = detection.detect(
        periods_restated_by_a_split("NVDA", 10.0, date(2024, 5, 29), date(2024, 8, 28))
    )

    def unlisted(*entry: tuple[str, date, str]) -> list[detection.Detected]:
        return detection.unlisted_splits(detected, table(*entry))

    assert unlisted(("NVDA", date(2024, 6, 10), "10:1")) == []
    assert unlisted() == detected
    assert unlisted(("NVDA", date(2024, 9, 1), "10:1")) == detected  # after the new basis began
    assert unlisted(("NVDA", date(2024, 6, 10), "5:1")) == detected  # another ratio
    assert unlisted(("AMD", date(2024, 6, 10), "10:1")) == detected  # another company
