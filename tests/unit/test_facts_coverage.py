"""scripts/facts_coverage.py: presence, the reports and the continuity check, without a database."""

import importlib.util
from datetime import date
from decimal import Decimal
from types import ModuleType

from marketlens.ingestion.metrics import ConceptMap
from marketlens.ingestion.xbrl import Fact
from tests.helpers import ROOT

SCRIPT = ROOT / "scripts" / "facts_coverage.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("facts_coverage", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fact(
    concept: str, unit: str = "USD", end: date = date(2024, 12, 31), taxonomy: str = "us-gaap"
) -> Fact:
    return Fact(
        taxonomy=taxonomy,
        concept=concept,
        unit=unit,
        value=Decimal(1),
        period_start=date(2024, 1, 1),
        period_end=end,
        accession_no="0000019617-25-000123",
        form="10-K",
        filed_on=date(2025, 2, 14),
        filing_fy=2024,
        filing_fp="FY",
        frame=None,
    )


CONCEPT_MAP = ConceptMap.model_validate(
    {
        "version": 1,
        "metrics": {
            "revenue": {
                "label": "Revenue",
                "kind": "flow",
                "unit": "USD",
                "concepts": ["us-gaap:Revenues", "us-gaap:SalesRevenueNet"],
            }
        },
    }
)


def test_presence_counts_facts_in_the_unit_since_the_date() -> None:
    script = load_script()
    facts = [
        fact("Revenues"),
        fact("Revenues"),
        fact("Revenues", unit="EUR"),
        fact("Revenues", end=date(2019, 12, 31)),
        fact("Other"),
        fact("SalesRevenueNet"),
    ]

    found = script.presence(
        facts, ["us-gaap:Revenues", "us-gaap:SalesRevenueNet", "us-gaap:Gone"], "USD"
    )

    assert found == {"us-gaap:Revenues": 2, "us-gaap:SalesRevenueNet": 1}


def test_the_cache_report_names_the_concept_that_supplies_each_company_and_who_has_none() -> None:
    script = load_script()
    report = script.cache_report(
        CONCEPT_MAP,
        {"AAA": [fact("Revenues")], "BBB": [fact("SalesRevenueNet")], "CCC": [fact("Other")]},
    )

    assert "revenue" in report and "2/3" in report
    assert "'us-gaap:Revenues': 1" in report and "'us-gaap:SalesRevenueNet': 1" in report
    assert "none: CCC" in report


def test_a_jump_is_a_move_of_more_than_the_threshold_from_the_year_before() -> None:
    script = load_script()

    year, change = script.jumps({2020: 100.0, 2021: 110.0, 2022: 200.0, 2024: 900.0})[0]
    assert year == 2022 and round(change, 4) == 0.8182
    assert script.jumps({2020: 100.0, 2021: 20.0}) == [(2021, -0.8)]
    assert script.jumps({2020: 0.0, 2021: 5.0}) == []


def test_the_resolved_report_counts_rows_annual_rows_and_derived_ones() -> None:
    script = load_script()
    rows = [
        ("AAA", "revenue", 2024, "FY", "reported"),
        ("AAA", "revenue", 2024, "Q4", "fy_minus_9m"),
        ("BBB", "revenue", 2024, "FY", "reported"),
    ]

    report = script.resolved_report(rows, ["AAA", "BBB", "CCC"], ["revenue", "capex"])

    assert "revenue" in report and "2/3 companies" in report and "3 rows" in report
    assert "2 FY rows" in report and "1 derived" in report
    assert "none: CCC" in report and "capex" in report


def test_the_continuity_report_lists_each_jump_and_counts_them() -> None:
    script = load_script()
    report = script.continuity_report(
        {
            ("AAA", "revenue"): {2020: 100.0, 2021: 400.0, 2022: 410.0},
            ("BBB", "net_income"): {2020: 100.0, 2021: 105.0},
        }
    )

    assert "AAA    revenue     fiscal 2021: +300%" in report
    assert "BBB" not in report and report.endswith("1 to read")
