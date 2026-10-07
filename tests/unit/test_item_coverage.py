"""scripts/item_coverage.py: measuring one parse, and the report, without the database."""

import importlib.util
from types import ModuleType
from typing import Any

from marketlens.ingestion.parsers.items import parse_items
from marketlens.ingestion.parsers.models import (
    ItemResult,
    ParseResult,
    ParseWarning,
    Section,
)
from tests.helpers import ROOT

SCRIPT = ROOT / "scripts" / "item_coverage.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("item_coverage", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


coverage = load_script()


class FakeFiling:
    def __init__(self, ticker: str = "AAA", form: str = "10-K") -> None:
        self.ticker, self.form, self.filed, self.accession = ticker, form, "2024-02-01", "0-24-1"


def section(code: str, start: int, end: int) -> Section:
    return Section(code, "Title", "x" * (end - start), start, end, end - start, "heading", 0.9)


def result_10k(*found: Section, warnings: tuple[ParseWarning, ...] = ()) -> ParseResult:
    sections = {s.item_code: s for s in found}
    items = tuple(
        ItemResult(code, "found", sections[code])
        if code in sections
        else ItemResult(code, "not_found")
        for code in ("1", "1A", "7", "7A", "8")
    )
    return ParseResult("10-K", items, warnings, "1")


def row(ticker: str = "AAA", form: str = "10-K", **statuses: str) -> Any:
    return coverage.Measured(ticker, form, "2024-02-01", "0-24-1", statuses, None, False)


# --------------------------------------------------------------------------------------
# Measuring one parse
# --------------------------------------------------------------------------------------


def test_the_largest_section_is_an_outlier_only_over_40_percent() -> None:
    small = result_10k(section("1A", 0, 300), section("7", 300, 700))
    large = result_10k(section("1A", 0, 100), section("7", 100, 600))

    assert coverage.largest_section(small, 1_000) is None  # 7 is 40%, not over
    assert coverage.largest_section(large, 1_000) == ("7", 0.5)
    assert coverage.largest_section(result_10k(), 1_000) is None
    assert coverage.largest_section(large, 0) is None


def test_item_order_is_broken_when_sections_are_out_of_item_order() -> None:
    in_order = result_10k(section("1A", 0, 100), section("7", 100, 200))
    swapped = result_10k(section("7", 0, 100), section("1A", 100, 200))  # MD&A first
    rejected = result_10k(
        section("1A", 0, 100), warnings=(ParseWarning("out_of_order", "7", 50, 60, 0.2),)
    )

    assert not coverage.is_order_broken(in_order)
    assert coverage.is_order_broken(swapped)
    assert coverage.is_order_broken(rejected)


def test_a_measured_row_keeps_the_required_items_only() -> None:
    result = result_10k(section("1A", 0, 100), section("8", 100, 200))

    measured = coverage.measure_result(FakeFiling(), result, 1_000)

    assert measured.statuses == {"1A": "found", "7": "not_found"}
    assert (measured.ticker, measured.form, measured.order_broken) == ("AAA", "10-K", False)


def test_a_real_parse_measures_as_expected() -> None:
    document = b"<p>Item 1A. Risk Factors</p><p>" + b"Risk. " * 600 + b"</p>"

    measured = coverage.measure_result(FakeFiling(), parse_items(document, "10-K"), 3_620)

    assert measured.statuses == {"1A": "found", "7": "not_found"}
    assert measured.largest is not None and measured.largest[0] == "1A"


# --------------------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------------------


def test_the_report_gives_rates_with_and_without_by_reference_filings() -> None:
    rows = [
        row("AAA", **{"1A": "found", "7": "found"}),
        row("AAA", **{"1A": "found", "7": "pointer"}),
        row("BBB", **{"1A": "found", "7": "by_reference"}),
        row("CCC", **{"1A": "not_found", "7": "not_found"}),
    ]

    text = coverage.report("10-K", rows)

    assert "Item 1A found: 3 of 4 (75.0%)" in text
    assert "Item 7 found: 1 of 4 (25.0%)" in text
    assert "covered (every required Item found): 1 of 4 (25.0%)" in text
    assert "without the 1 by-reference filings: 1 of 3 (33.3%)" in text


def test_misses_are_listed_by_company_and_status_most_first() -> None:
    rows = [
        row("AAA", **{"1A": "found", "7": "pointer"}),
        row("CCC", **{"1A": "not_found", "7": "not_found"}),
        row("CCC", **{"1A": "found", "7": "not_found"}),
    ]

    lines = coverage.misses_by_company(rows)

    assert lines[1].split() == ["CCC", "(2)", "1A", "not_found", "1,", "7", "not_found", "2"]
    assert lines[2].split() == ["AAA", "(1)", "7", "pointer", "1"]
    assert coverage.misses_by_company([row(**{"1A": "found", "7": "found"})]) == ["  misses: none"]


def test_outliers_are_counted_by_item_and_listed() -> None:
    large = coverage.Measured("AAA", "10-K", "2024", "acc", {}, ("8", 0.45), False)
    broken = coverage.Measured("BBB", "10-K", "2024", "acc2", {}, None, True)

    lines = coverage.outliers([large, broken])

    assert lines[0] == "  sections over 40% of their document: 1 (by Item: 8 1)"
    assert "Item 8 45%" in lines[1]
    assert lines[2] == "  filings with Item order broken: 1"
    assert "BBB" in lines[3]


def sized(ticker: str, accession: str, **lengths: int) -> Any:
    return coverage.Measured(ticker, "10-K", "2024", accession, {}, None, False, lengths)


def test_sections_far_from_their_company_median_are_flagged() -> None:
    rows = [
        sized("AAA", "a1", **{"7": 40_000, "1A": 20_000}),
        sized("AAA", "a2", **{"7": 42_000, "1A": 21_000}),
        sized("AAA", "a3", **{"7": 9_000, "1A": 22_000}),  # 7 under half of the median 40,000
        sized("AAA", "a4", **{"7": 41_000, "1A": 50_000}),  # 1A over twice the median 21,500
        sized("BBB", "b1", **{"7": 1_000}),  # BBB has too few filings for a median
        sized("BBB", "b2", **{"7": 90_000}),
    ]

    lines = coverage.length_outliers(rows)

    assert lines[0] == "  sections under half or over twice their company's median: 2"
    assert "a4  Item 1A 50,000 characters, company median 21,500" in lines[1]
    assert "a3  Item 7 9,000 characters, company median 40,500" in lines[2]


def test_a_measured_row_records_every_found_sections_length() -> None:
    result = result_10k(section("1A", 0, 100), section("8", 100, 350))

    assert coverage.measure_result(FakeFiling(), result, 1_000).lengths == {"1A": 100, "8": 250}


def test_a_10q_report_names_its_required_item() -> None:
    assert "Item I.2 found: 1 of 1 (100.0%)" in coverage.report(
        "10-Q", [row(form="10-Q", **{"I.2": "found"})]
    )
