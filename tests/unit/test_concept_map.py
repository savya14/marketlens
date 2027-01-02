"""config/concept_map.yaml and its loader (spec xbrl-facts.md 5)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from marketlens.ingestion.company_master import load_universe
from marketlens.ingestion.metrics import (
    ConceptMap,
    ConceptMapError,
    load_concept_map,
    validate_concepts,
)
from tests.helpers import ROOT

CONCEPT_MAP = ROOT / "config" / "concept_map.yaml"


def write(tmp_path: Path, document: dict[str, Any]) -> Path:
    path = tmp_path / "map.yaml"
    path.write_text(yaml.safe_dump(document))
    return path


def metric(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "label": "Revenue",
        "kind": "flow",
        "unit": "USD",
        "concepts": ["us-gaap:Revenues", "us-gaap:SalesRevenueNet"],
    }
    values.update(overrides)
    return values


# --------------------------------------------------------------------------------------
# The real file
# --------------------------------------------------------------------------------------


def test_the_real_map_loads_and_has_the_eighteen_metrics() -> None:
    concept_map = load_concept_map(CONCEPT_MAP)

    assert len(concept_map.metrics) == 18
    # FR-4.1 (dividends as two metrics) plus diluted_shares and cost_of_revenue.
    assert {
        "revenue",
        "gross_profit",
        "dividends_per_share",
        "dividends_paid",
        "cost_of_revenue",
    } <= set(concept_map.metrics)


def test_the_non_additive_metrics_are_per_share_and_weighted_figures() -> None:
    metrics = load_concept_map(CONCEPT_MAP).metrics

    assert {name for name, spec in metrics.items() if not spec.additive} == {
        "eps_diluted",
        "diluted_shares",
    }


def test_the_metrics_with_different_definitions_take_one_concept_for_the_whole_series() -> None:
    metrics = load_concept_map(CONCEPT_MAP).metrics

    assert {name for name, spec in metrics.items() if spec.choice == "company"} == {
        "cash",
        "shareholders_equity",
        "long_term_debt",
        "dividends_paid",
        "dividends_per_share",
        "shares_outstanding",
    }
    assert {name for name, spec in metrics.items() if spec.by == "order"} == set()
    assert metrics["shares_outstanding"].concepts == (
        "us-gaap:CommonStockSharesOutstanding",
        "dei:EntityCommonStockSharesOutstanding",
    )


def test_the_revenue_order_puts_total_revenues_before_the_contract_revenue_concept() -> None:
    concepts = load_concept_map(CONCEPT_MAP).metrics["revenue"].concepts

    assert concepts.index("us-gaap:Revenues") < concepts.index(
        "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"
    )


def test_every_override_names_a_ticker_of_the_universe() -> None:
    concept_map = load_concept_map(CONCEPT_MAP)
    universe = {entry.ticker for entry in load_universe(ROOT / "config" / "universe.yaml")}

    assert set(concept_map.overrides) <= universe


def test_units_and_kinds_agree_for_the_per_share_and_balance_sheet_metrics() -> None:
    metrics = load_concept_map(CONCEPT_MAP).metrics

    assert metrics["eps_diluted"].unit == "USD/shares" and metrics["eps_diluted"].kind == "flow"
    assert metrics["total_assets"].kind == "stock" and metrics["operating_cash_flow"].kind == "flow"


# --------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        metric(kind="duration"),
        metric(unit="EUR"),
        metric(concepts=[]),
        metric(concepts=["Revenues"]),
        metric(concepts=["ifrs-full:Revenue"]),
        metric(concepts=["us-gaap:Revenues", "us-gaap:Revenues"]),
        metric(choice="sometimes"),
        metric(by="luck", choice="company"),
        metric(by="order"),  # `by` belongs to choice: company
        metric(extra_key=1),
    ],
)
def test_a_bad_metric_is_a_concept_map_error(tmp_path: Path, bad: dict[str, Any]) -> None:
    with pytest.raises(ConceptMapError):
        load_concept_map(write(tmp_path, {"version": 1, "metrics": {"revenue": bad}}))


def test_an_override_for_an_unknown_metric_is_an_error(tmp_path: Path) -> None:
    document = {
        "version": 1,
        "metrics": {"revenue": metric()},
        "overrides": {"AAPL": {"profit": {"concepts": ["us-gaap:Profit"]}}},
    }

    with pytest.raises(ConceptMapError, match="unknown metrics"):
        load_concept_map(write(tmp_path, document))


def test_a_missing_or_broken_file_is_a_concept_map_error(tmp_path: Path) -> None:
    with pytest.raises(ConceptMapError, match="not found"):
        load_concept_map(tmp_path / "nope.yaml")
    broken = tmp_path / "broken.yaml"
    broken.write_text("metrics: [unclosed")
    with pytest.raises(ConceptMapError, match="not valid YAML"):
        load_concept_map(broken)
    empty = tmp_path / "empty.yaml"
    empty.write_text("")
    with pytest.raises(ConceptMapError):
        load_concept_map(empty)


def test_validate_concepts_returns_what_it_accepts() -> None:
    assert validate_concepts(("us-gaap:A", "dei:B")) == ("us-gaap:A", "dei:B")


# --------------------------------------------------------------------------------------
# Overrides
# --------------------------------------------------------------------------------------


def with_override(**override: Any) -> ConceptMap:
    return ConceptMap.model_validate(
        {
            "version": 1,
            "metrics": {"revenue": metric()},
            "overrides": {"AAPL": {"revenue": override}},
        }
    )


@pytest.mark.parametrize(
    ("override", "want"),
    [
        ({"mode": "replace", "concepts": ["us-gaap:X"]}, ("us-gaap:X",)),
        ({"concepts": ["us-gaap:X"]}, ("us-gaap:X",)),  # replace is the default
        (
            {"mode": "prepend", "concepts": ["us-gaap:X"]},
            ("us-gaap:X", "us-gaap:Revenues", "us-gaap:SalesRevenueNet"),
        ),
        (
            {"mode": "append", "concepts": ["us-gaap:X"]},
            ("us-gaap:Revenues", "us-gaap:SalesRevenueNet", "us-gaap:X"),
        ),
        (
            {"mode": "prepend", "concepts": ["us-gaap:SalesRevenueNet"]},
            ("us-gaap:SalesRevenueNet", "us-gaap:Revenues"),  # named twice: first place wins
        ),
    ],
)
def test_an_override_changes_one_companys_list(
    override: dict[str, Any], want: tuple[str, ...]
) -> None:
    concept_map = with_override(**override)

    assert concept_map.concepts_for("revenue", "AAPL") == want
    assert concept_map.concepts_for("revenue", "MSFT") == (
        "us-gaap:Revenues",
        "us-gaap:SalesRevenueNet",
    )


def test_the_real_overrides_extend_the_shared_lists() -> None:
    concept_map = load_concept_map(CONCEPT_MAP)

    assert concept_map.concepts_for("net_income", "CAT") == (
        "us-gaap:NetIncomeLoss",
        "us-gaap:NetIncomeLossAvailableToCommonStockholdersBasic",
    )
    assert concept_map.concepts_for("net_income", "AAPL") == ("us-gaap:NetIncomeLoss",)
    assert concept_map.concepts_for("revenue", "NEE")[0] == (
        "us-gaap:RegulatedAndUnregulatedOperatingRevenue"
    )
    assert concept_map.concepts_for("revenue", "NEE")[1:] == concept_map.concepts_for(
        "revenue", "AAPL"
    )
    # GE changed its tag in 2023 and restated the years before it under the new one.
    assert concept_map.concepts_for("capex", "GE") == (
        "us-gaap:PaymentsToAcquireProductiveAssets",
        "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment",
    )


def test_only_figures_that_cannot_be_negative_refuse_a_negative_derived_quarter() -> None:
    metrics = load_concept_map(CONCEPT_MAP).metrics

    assert {name for name, spec in metrics.items() if spec.non_negative} == {
        "revenue",
        "cost_of_revenue",
        "rnd_expense",
        "capex",
        "dividends_per_share",
        "dividends_paid",
    }


def test_only_dividends_per_share_checks_its_cumulative_figures_against_the_quarters() -> None:
    metrics = load_concept_map(CONCEPT_MAP).metrics

    assert {name for name, spec in metrics.items() if spec.cumulative_floor} == {
        "dividends_per_share"
    }
