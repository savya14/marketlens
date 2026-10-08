"""Flattening company facts (spec xbrl-facts.md 4.2): the JPMorgan fixture and small payloads."""

import json
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from marketlens.ingestion.xbrl import (
    FACT_TAXONOMIES,
    Fact,
    FactsPayloadError,
    flatten_company_facts,
    start_cutoff,
)
from tests.helpers import SecFixtures

EARLY = date(1990, 1, 1)
ACCN = "0000019617-25-000123"


def payload(*rows: dict[str, Any], taxonomy: str = "us-gaap", unit: str = "USD") -> dict[str, Any]:
    return {"cik": 19617, "facts": {taxonomy: {"Revenues": {"units": {unit: list(rows)}}}}}


def row(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "start": "2024-01-01",
        "end": "2024-12-31",
        "val": 100,
        "accn": ACCN,
        "fy": 2024,
        "fp": "FY",
        "form": "10-K",
        "filed": "2025-02-14",
    }
    values.update(overrides)
    return values


# --------------------------------------------------------------------------------------
# The JPMorgan fixture
# --------------------------------------------------------------------------------------


def fixture_rows(sec_fixtures: SecFixtures) -> list[tuple[str, dict[str, Any]]]:
    data = json.loads(sec_fixtures.company_facts)
    return [
        (taxonomy, fact)
        for taxonomy, concepts in data["facts"].items()
        for body in concepts.values()
        for facts in body["units"].values()
        for fact in facts
    ]


def test_every_row_of_the_fixture_is_kept_or_counted_as_skipped(sec_fixtures: SecFixtures) -> None:
    result = flatten_company_facts(json.loads(sec_fixtures.company_facts), ended_on_or_after=EARLY)

    assert len(result.facts) + sum(result.skipped.values()) == len(fixture_rows(sec_fixtures))


def test_only_the_taxonomies_and_forms_we_keep_survive(sec_fixtures: SecFixtures) -> None:
    result = flatten_company_facts(json.loads(sec_fixtures.company_facts), ended_on_or_after=EARLY)

    assert {fact.taxonomy for fact in result.facts} <= set(FACT_TAXONOMIES)
    assert {fact.form for fact in result.facts} <= {"10-K", "10-Q"}
    # The fixture has 424B2 and DEF 14A rows (fy null) and ffd, ecd, invest and srt concepts.
    assert result.skipped["form"] > 0 and result.skipped["taxonomy"] > 0
    assert result.skipped["malformed"] == 0


def test_values_are_exact_decimals_and_instants_have_no_start(sec_fixtures: SecFixtures) -> None:
    result = flatten_company_facts(json.loads(sec_fixtures.company_facts), ended_on_or_after=EARLY)
    eps = [f for f in result.facts if f.concept == "EarningsPerShareDiluted"]
    assets = [f for f in result.facts if f.concept == "Assets"]

    assert eps and all(f.unit == "USD/shares" and isinstance(f.value, Decimal) for f in eps)
    assert all(f.value == Decimal(str(float(f.value))) for f in eps)  # no binary noise
    assert assets and all(f.period_start is None for f in assets)
    assert all(f.period_start is not None for f in result.facts if f.concept == "NetIncomeLoss")


def test_the_period_is_repeated_once_per_filing_that_reports_it(sec_fixtures: SecFixtures) -> None:
    result = flatten_company_facts(json.loads(sec_fixtures.company_facts), ended_on_or_after=EARLY)
    by_period: dict[tuple[str, str, date | None, date], set[str]] = {}
    for fact in result.facts:
        by_period.setdefault(
            (fact.concept, fact.unit, fact.period_start, fact.period_end), set()
        ).add(fact.accession_no)

    assert max(len(accessions) for accessions in by_period.values()) >= 3


def test_the_start_year_cut_keeps_the_year_before(sec_fixtures: SecFixtures) -> None:
    data = json.loads(sec_fixtures.company_facts)
    everything = flatten_company_facts(data, ended_on_or_after=EARLY)
    cut = flatten_company_facts(data, ended_on_or_after=date(2025, 1, 1))

    assert cut.skipped["before_start"] > 0
    assert all(f.period_end >= date(2025, 1, 1) for f in cut.facts)
    assert len(cut.facts) + cut.skipped["before_start"] == len(everything.facts)


def test_the_fixtures_own_frames_and_filing_labels_survive(sec_fixtures: SecFixtures) -> None:
    result = flatten_company_facts(json.loads(sec_fixtures.company_facts), ended_on_or_after=EARLY)

    assert any(f.frame is not None for f in result.facts)
    assert any(f.frame is None for f in result.facts)
    assert {f.filing_fp for f in result.facts} <= {"FY", "Q1", "Q2", "Q3", None}


# --------------------------------------------------------------------------------------
# Small payloads
# --------------------------------------------------------------------------------------


def one(*rows: dict[str, Any], **kwargs: Any) -> list[Fact]:
    return flatten_company_facts(payload(*rows, **kwargs), ended_on_or_after=EARLY).facts


def test_a_floats_digits_are_kept_as_printed() -> None:
    (fact,) = one(row(val=6.13), row(val=0.1, end="2023-12-31", start="2023-01-01"))[:1]

    assert fact.value == Decimal("6.13") and str(fact.value) == "6.13"


def test_an_integer_value_is_exact() -> None:
    (fact,) = one(row(val=416161000000))

    assert fact.value == Decimal(416161000000)


@pytest.mark.parametrize(
    "bad",
    [
        {"val": True},
        {"val": "100"},
        {"val": None},
        {"val": float("nan")},
        {"end": "2024-13-01"},
        {"end": None},
        {"start": "2025-01-01"},  # after the end
        {"accn": "123"},
        {"accn": 5},
        {"filed": "yesterday"},
    ],
)
def test_a_malformed_row_is_counted_and_skipped_never_raised(bad: dict[str, Any]) -> None:
    result = flatten_company_facts(payload(row(**bad)), ended_on_or_after=EARLY)

    assert result.facts == [] and result.skipped["malformed"] == 1


def test_a_missing_key_is_malformed() -> None:
    broken = row()
    del broken["accn"]

    assert flatten_company_facts(payload(broken), ended_on_or_after=EARLY).skipped["malformed"] == 1


def test_optional_fields_may_be_absent_or_odd() -> None:
    (fact,) = one(row(fy=None, fp=None, start=None, frame="CY2024Q4I"))
    (odd,) = one(row(fy="2024", fp=4, frame=7))

    assert (fact.filing_fy, fact.filing_fp, fact.period_start, fact.frame) == (
        None,
        None,
        None,
        "CY2024Q4I",
    )
    assert (odd.filing_fy, odd.filing_fp, odd.frame) == (None, None, None)


def test_other_forms_and_taxonomies_are_counted_by_reason() -> None:
    result = flatten_company_facts(
        {
            "facts": {
                "us-gaap": {
                    "Revenues": {"units": {"USD": [row(), row(form="8-K"), row(form="DEF 14A")]}}
                },
                "ffd": {"X": {"units": {"USD": [row(), row()]}}},
                "dei": {"EntityPublicFloat": {"units": {"USD": [row(form="10-Q/A")]}}},
            }
        },
        ended_on_or_after=EARLY,
    )

    assert [f.form for f in result.facts] == ["10-K", "10-Q/A"]
    assert result.skipped == {"form": 2, "taxonomy": 2}


def test_a_repeated_key_keeps_the_later_row_and_counts_it() -> None:
    result = flatten_company_facts(payload(row(val=1), row(val=2)), ended_on_or_after=EARLY)

    assert [f.value for f in result.facts] == [Decimal(2)] and result.skipped["duplicate"] == 1


def test_the_same_period_in_two_units_or_two_filings_is_not_a_repeat() -> None:
    other = "0000019617-26-000001"
    facts = one(row(), row(accn=other), row(start=None))

    assert len(facts) == 3


def test_a_payload_without_facts_is_an_error() -> None:
    bad_payloads: list[dict[str, Any]] = [{}, {"facts": []}, {"facts": None}]
    for bad in bad_payloads:
        with pytest.raises(FactsPayloadError):
            flatten_company_facts(bad, ended_on_or_after=EARLY)


def test_odd_nesting_is_malformed_not_a_crash() -> None:
    result = flatten_company_facts(
        {
            "facts": {
                "us-gaap": {
                    "A": 5,
                    "B": {"units": []},
                    "C": {"units": {"USD": 3}},
                    "D": {"units": {"USD": [7]}},
                }
            }
        },
        ended_on_or_after=EARLY,
    )

    assert result.facts == [] and result.skipped["malformed"] == 3


def test_start_cutoff_is_january_first_of_the_year_before() -> None:
    assert start_cutoff(2019) == date(2018, 1, 1)
    assert start_cutoff(2024) == date(2023, 1, 1)
