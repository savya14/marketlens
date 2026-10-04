"""The Item parser (ingestion/parsers/items.py): the fixture filings and a few small pages.

Written before the parser existed, from docs/specs/item-parser.md. The fixture tests check each
document against expected_items.yaml. The small-page tests pin one rule each, so a failure on a
20 MB filing can be reproduced on a page you can read. If one contradicts the spec, the spec wins
and the test is wrong.

Stage 1 of the parser finds Items by their headings only. The cases that need the section-title
fallback (stage 2, spec 4.6) are marked as strict expected failures, so they fail loudly once
stage 2 makes them pass and the mark has to go. Run with --runxfail to see every real result.
"""

# The test data contains typographic quotes and dashes on purpose.
# ruff: noqa: RUF001

import html
import re
import time
from typing import Any

import pytest

from marketlens.ingestion.parsers.items import PARSER_VERSION, parse_items
from marketlens.ingestion.parsers.models import (
    ITEM_CODES,
    REQUIRED_ITEMS,
    VALID_MIN_CONFIDENCE,
    ItemStatus,
    ParseResult,
    ParseWarning,
    Section,
)
from marketlens.ingestion.parsers.text import squash, visible_text
from tests.helpers import FilingDocuments, ItemLabels, locate_label

ITEMS = ItemLabels()
LABELS = ITEMS.documents
MAX_SECONDS_PER_FILING = 30

STAGE_2 = "stage 2: an Item found by its title (spec 4.6)"
STAGE_2_MARK = pytest.mark.xfail(strict=True, reason=STAGE_2)
# The fixtures whose asserted Items include one found by its title, not by an Item heading.
NEEDS_TITLE_FALLBACK = {
    doc_id: STAGE_2
    for doc_id in (
        "cvx-10k-2026-02-24",
        "de-10k-2025-12-18",
        "etn-10k-2026-02-26",
        "ge-10k-2019-02-26",
        "ge-10k-2023-02-10",
        "ge-10k-2025-02-03",
        "ge-10q-2024-04-23",
        "intc-10k-2026-01-23",
        "jpm-10k-2020-02-25",
        "mcd-10k-2020-02-26",
        "ms-10k-2019-02-26",
        "ms-10q-2019-05-03",
        "so-10k-2023-02-16",
    )
}
# Bank of America's Item 7 heading block reads "Item 7. Bank of America Corporation and
# Subsidiaries"; the MD&A title is the next block. The section is right, the title is not.
WAITING_FOR_SAVYA = {"bac-10k-2021-02-24": "Item 7 title: the company name; waiting for Savya"}


def fixture_ids(expected_failures: dict[str, str]) -> list[Any]:
    """Every fixture id, those in `expected_failures` marked strict xfail with their reason."""
    return [
        pytest.param(doc_id, marks=pytest.mark.xfail(strict=True, reason=reason))
        if (reason := expected_failures.get(doc_id))
        else doc_id
        for doc_id in sorted(LABELS)
    ]


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------


class Parsed:
    """Each fixture parsed once per session, with the time it took."""

    def __init__(self, documents: FilingDocuments) -> None:
        self._documents = documents
        self._results: dict[str, ParseResult] = {}
        self.seconds: dict[str, float] = {}

    def get(self, doc_id: str) -> ParseResult:
        if doc_id not in self._results:
            form = self._documents.entries[doc_id]["form"]
            started = time.perf_counter()
            self._results[doc_id] = parse_items(self._documents.read(doc_id), form)
            self.seconds[doc_id] = time.perf_counter() - started
        return self._results[doc_id]


@pytest.fixture(scope="session")
def parsed(filing_documents: FilingDocuments) -> Parsed:
    return Parsed(filing_documents)


def by_code(result: ParseResult) -> dict[str, Section]:
    return {section.item_code: section for section in result.sections}


def statuses(result: ParseResult) -> dict[str, ItemStatus]:
    return {item.item_code: item.status for item in result.items}


def warnings_for(result: ParseResult, code: str) -> list[ParseWarning]:
    return [warning for warning in result.warnings if warning.item_code == code]


def is_valid(section: Section | None) -> bool:
    return section is not None and section.parse_confidence >= VALID_MIN_CONFIDENCE


def titles_match(found: str, expected: str) -> bool:
    a, b = squash(found), squash(expected)
    return a in b or b in a


def offset_problems(section: Section, visible: str) -> list[str]:
    """The text-space rules every section obeys."""
    problems = []
    if not 0 <= section.char_start < section.char_end <= len(visible):
        problems.append(f"offsets {section.char_start}:{section.char_end} are outside the text")
    if section.text != visible[section.char_start : section.char_end]:
        problems.append("text is not visible_text(document)[char_start:char_end]")
    if section.char_count != len(section.text) or section.char_count != (
        section.char_end - section.char_start
    ):
        problems.append("char_count is not len(text) and char_end - char_start")
    return problems


def order_problems(result: ParseResult) -> list[str]:
    """Sections come in document order and do not overlap."""
    problems = []
    for earlier, later in zip(result.sections, result.sections[1:], strict=False):
        if earlier.char_start >= later.char_start:
            problems.append(f"Item {later.item_code} is listed after Item {earlier.item_code}")
        elif earlier.char_end > later.char_start:
            problems.append(f"Item {earlier.item_code} overlaps Item {later.item_code}")
    return problems


def status_problems(result: ParseResult, form: str) -> list[str]:
    """The status follows from the Items' statuses (models.py derives it; this re-derives)."""
    found = {code for code, status in statuses(result).items() if status == "found"}
    required_found = all(code in found for code in REQUIRED_ITEMS[form])
    expected = "ok" if required_found else "partial" if found else "unsupported"
    return [] if result.status == expected else [f"status {result.status!r}, expected {expected!r}"]


def warning_problems(result: ParseResult, visible: str) -> list[str]:
    """Every Item that is not found says why, and every warning's numbers make sense."""
    problems = []
    about_document = any(warning.item_code is None for warning in result.warnings)
    for item in result.items:
        if (
            item.status != "found"
            and not about_document
            and not warnings_for(result, item.item_code)
        ):
            problems.append(f"Item {item.item_code} is {item.status} with no warning")
    for warning in result.warnings:
        if warning.item_code is not None and warning.item_code not in ITEM_CODES[result.form_type]:
            problems.append(f"warning for unknown Item {warning.item_code!r}")
        if warning.char_end is not None and warning.char_end > len(visible):
            problems.append(f"warning {warning.code} ends at {warning.char_end}, past the text")
    return problems


def problems_with_present_item(
    section: Section | None, label: dict[str, Any], visible: str
) -> list[str]:
    if section is None:
        return ["not returned"]
    problems = offset_problems(section, visible)
    if not is_valid(section):
        problems.append(f"confidence {section.parse_confidence} is below {VALID_MIN_CONFIDENCE}")
    if section.parse_method != label["via"]:
        problems.append(f"parse_method {section.parse_method!r}, expected {label['via']!r}")
    if not titles_match(section.title, label["title"]):
        problems.append(f"title {section.title!r}, expected {label['title']!r}")
    # exact, for Item headings and title headings alike
    problems += boundary_problems(section, locate_label(visible, label), visible)
    return problems


def boundary_problems(section: Section, located: tuple[int, int] | None, visible: str) -> list[str]:
    """A heading label gives exact boundaries: the start of this heading, the start of the next.

    Whitespace at the edges of the section does not count: the parser may or may not trim it.
    """
    if located is None:
        return ["the label is not in the document (test_item_labels.py says why)"]
    start = section.char_start + len(section.text) - len(section.text.lstrip())
    end = section.char_start + len(section.text.rstrip())
    expected_end = len(visible[: located[1]].rstrip())
    problems = []
    if start != located[0]:
        problems.append(f"starts at {start}, its heading is at {located[0]}")
    if end != expected_end:
        problems.append(f"ends at {end}, the next heading is at {expected_end}")
    return problems


# --------------------------------------------------------------------------------------
# The fixture filings
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("doc_id", fixture_ids(NEEDS_TITLE_FALLBACK | WAITING_FOR_SAVYA))
def test_labelled_items_are_found_and_match(
    doc_id: str, parsed: Parsed, filing_documents: FilingDocuments
) -> None:
    sections = by_code(parsed.get(doc_id))
    visible = filing_documents.text(doc_id)
    problems = {
        code: found
        for code, label in LABELS[doc_id]["items"].items()
        if label["status"] == "present"
        and label.get("required", True)
        and not label.get("held", False)
        and (found := problems_with_present_item(sections.get(code), label, visible))
    }
    assert not problems, f"{doc_id}: {problems}"


@pytest.mark.parametrize("doc_id", fixture_ids(NEEDS_TITLE_FALLBACK))
def test_each_items_status_is_the_one_the_label_asserts(doc_id: str, parsed: Parsed) -> None:
    found = statuses(parsed.get(doc_id))
    wrong = {
        code: f"{found[code]!r}, expected {expected!r}"
        for code in LABELS[doc_id]["items"]
        if (expected := ITEMS.expected_status(doc_id, code)) is not None and found[code] != expected
    }
    assert not wrong, f"{doc_id}: {wrong}"


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_every_result_is_well_formed(
    doc_id: str, parsed: Parsed, filing_documents: FilingDocuments
) -> None:
    result = parsed.get(doc_id)
    form = LABELS[doc_id]["form"]
    visible = filing_documents.text(doc_id)
    codes = [section.item_code for section in result.sections]
    assert len(codes) == len(set(codes))
    assert set(codes) <= set(ITEM_CODES[form])
    assert result.parser_version == PARSER_VERSION
    assert result.form_type == form
    assert tuple(item.item_code for item in result.items) == ITEM_CODES[form]
    assert order_problems(result) == []
    assert status_problems(result, form) == []
    assert warning_problems(result, visible) == []
    for section in result.sections:
        assert offset_problems(section, visible) == []
        assert 0.0 <= section.parse_confidence <= 1.0
        assert section.parse_method in {"heading", "section_title"}  # llm_assisted is not built
        if section.parse_method == "section_title":  # the fallback covers 10-K 1A and 7, 10-Q I.2
            assert (form, section.item_code) in {("10-K", "1A"), ("10-K", "7"), ("10-Q", "I.2")}


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_every_fixture_parses_in_time(doc_id: str, parsed: Parsed) -> None:
    parsed.get(doc_id)
    assert parsed.seconds[doc_id] < MAX_SECONDS_PER_FILING


@STAGE_2_MARK
@pytest.mark.parametrize("form", ["10-K", "10-Q"])
def test_the_filings_the_labels_expect_to_be_covered_are(form: str, parsed: Parsed) -> None:
    docs = sorted(doc_id for doc_id, document in LABELS.items() if document["form"] == form)
    expected = {doc_id for doc_id in docs if ITEMS.is_covered(doc_id)}
    covered = {doc_id for doc_id in docs if parsed.get(doc_id).status == "ok"}

    if form == "10-K":
        assert covered == expected  # the share follows from the labels, not a number written here
    else:  # a not-required label (JPM 10-Q) may or may not be found
        assert expected <= covered


# --------------------------------------------------------------------------------------
# Small pages: one rule each
# --------------------------------------------------------------------------------------


def prose(marker: str, chars: int = 4_000) -> str:
    """About `chars` characters of plain sentences, beginning with `marker`."""
    sentence = " The company describes this matter in some detail for the readers of this report."
    return marker + (sentence * (chars // len(sentence) + 1))[:chars]


def page(*blocks: str) -> bytes:
    html = "<html><head><title>Form</title></head><body>" + "".join(blocks) + "</body></html>"
    return html.encode("utf-8")


def heading(text: str) -> str:
    return f"<p><b>{text}</b></p>"


def body(text: str) -> str:
    return f"<p>{text}</p>"


def begins(section: Section, heading: str, marker: str) -> bool:
    """The section starts with its own heading, then the first word of its body."""
    return squash(section.text).startswith(squash(html.unescape(heading) + marker))


MDA = "Item 7. Management's Discussion and Analysis of Financial Condition and Results"
MARKET = "Item 7A. Quantitative and Qualitative Disclosures About Market Risk"


def parse_page(document: bytes, form: str = "10-K") -> tuple[ParseResult, dict[str, Section]]:
    """Parse a page and check the rules that hold for every result, whatever the page says."""
    result = parse_items(document, form)
    visible = visible_text(document)
    for section in result.sections:
        assert offset_problems(section, visible) == []
    assert order_problems(result) == []
    assert status_problems(result, form) == []
    assert warning_problems(result, visible) == []
    return result, by_code(result)


def annual_report(*, contents: bool = False, risk_heading: str = "Item 1A. Risk Factors") -> str:
    """A 10-K with every Item the parser keeps, each body starting with a marker word."""
    toc = (
        "<table>"
        + "".join(
            f"<tr><td>{item}</td><td>{page_no}</td></tr>"
            for item, page_no in [
                ("Item 1. Business", 3),
                ("Item 1A. Risk Factors", 9),
                ("Item 1B. Unresolved Staff Comments", 20),
                ("Item 7. Management's Discussion and Analysis", 30),
                ("Item 7A. Quantitative and Qualitative Disclosures About Market Risk", 41),
                ("Item 8. Financial Statements and Supplementary Data", 42),
                ("Item 9. Changes in and Disagreements with Accountants", 80),
            ]
        )
        + "</table>"
        if contents
        else ""
    )
    return (
        toc
        + heading("Item 1. Business")
        + body(prose("BUSINESSBODY"))
        + heading(risk_heading)
        + body(prose("RISKBODY"))
        + heading("Item 1B. Unresolved Staff Comments")
        + body("UNRESOLVEDBODY None.")
        + heading("Item 7. Management's Discussion and Analysis of Financial Condition and Results")
        + body(prose("MDABODY"))
        + heading("Item 7A. Quantitative and Qualitative Disclosures About Market Risk")
        + body(prose("MARKETBODY", 2_800))
        + heading("Item 8. Financial Statements and Supplementary Data")
        + body(prose("STATEMENTSBODY"))
        + heading("Item 9. Changes in and Disagreements with Accountants")
        + body("NINEBODY None.")
    )


def test_a_plain_10k_gives_each_item_its_own_body() -> None:
    _, sections = parse_page(page(annual_report()))

    assert set(sections) == {"1", "1A", "7", "7A", "8"}
    for code, heading, marker in [
        ("1", "Item 1. Business", "BUSINESSBODY"),
        ("1A", "Item 1A. Risk Factors", "RISKBODY"),
        ("7", MDA, "MDABODY"),
        ("7A", MARKET, "MARKETBODY"),
        ("8", "Item 8. Financial Statements and Supplementary Data", "STATEMENTSBODY"),
    ]:
        assert begins(sections[code], heading, marker), code
        assert is_valid(sections[code]) and sections[code].parse_method == "heading"
    assert "UNRESOLVEDBODY" not in sections["1A"].text  # Item 1B ends it, though 1B is not kept
    assert "Item 1B" not in sections["1A"].text  # the next heading starts the next section
    assert "NINEBODY" not in sections["8"].text


def test_a_result_with_every_required_item_has_status_ok() -> None:
    result, _ = parse_page(page(annual_report()))

    assert result.status == "ok"
    assert result.parser_version == PARSER_VERSION


def test_the_contents_page_is_skipped() -> None:
    _, sections = parse_page(page(annual_report(contents=True)))

    assert begins(sections["1A"], "Item 1A. Risk Factors", "RISKBODY")
    assert "Unresolved Staff Comments" not in sections["1A"].text
    assert begins(sections["7"], MDA, "MDABODY")


@pytest.mark.parametrize(
    "risk_heading",
    [
        "ITEM 1A. RISK FACTORS",
        "item 1a. risk factors",
        "Item 1A—Risk Factors",
        "Item 1A – Risk Factors",
        "Item 1A: Risk Factors",
        "Item&nbsp;1A.&nbsp;Risk&nbsp;Factors",
        "Item 1A.Risk Factors",
    ],
)
def test_heading_spellings(risk_heading: str) -> None:
    _, sections = parse_page(page(annual_report(risk_heading=risk_heading)))

    assert is_valid(sections["1A"])
    assert begins(sections["1A"], risk_heading, "RISKBODY")
    assert squash(sections["1A"].title) == "riskfactors"


def test_a_heading_split_across_table_cells() -> None:
    split = "<table><tr><td>Item 1A.</td><td>Risk Factors</td></tr></table>" + body(
        prose("RISKBODY")
    )
    html = annual_report().replace(
        heading("Item 1A. Risk Factors") + body(prose("RISKBODY")), split
    )

    _, sections = parse_page(page(html))

    assert begins(sections["1A"], "Item 1A. Risk Factors", "RISKBODY")


def test_a_mention_of_an_item_is_not_a_heading() -> None:
    mention = body(
        prose("BUSINESSBODY", 2_500)
        + " For the risks, see Item 1A. Risk Factors, and Part II, Item 7 of this report. "
        + prose("MOREBUSINESS", 1_500)
    )
    html = annual_report().replace(body(prose("BUSINESSBODY")), mention)

    _, sections = parse_page(page(html))

    assert "MOREBUSINESS" in sections["1"].text
    assert begins(sections["1A"], "Item 1A. Risk Factors", "RISKBODY")


def test_a_heading_repeated_as_a_page_header_does_not_split_the_item() -> None:
    header = heading(
        "Item 7. Management's Discussion and Analysis of Financial Condition and Results"
    )
    html = annual_report().replace(
        body(prose("MDABODY")),
        body(prose("MDABODY", 2_000)) + header + body(prose("MDASECONDPAGE", 2_000)),
    )

    _, sections = parse_page(page(html))

    assert "MDASECONDPAGE" in sections["7"].text
    assert begins(sections["7A"], MARKET, "MARKETBODY")


def test_a_title_less_page_header_in_front_of_a_heading_belongs_to_the_section_before() -> None:
    html = annual_report().replace(
        heading("Item 1A. Risk Factors"), body("PART I Item 1A") + heading("Item 1A. Risk Factors")
    )
    html = html.replace(
        heading("Item 1B. Unresolved Staff Comments"),
        body("PART I Item 1B, 2, 3, 4") + heading("Item 1B. Unresolved Staff Comments"),
    )

    _, sections = parse_page(page(html))

    assert begins(sections["1A"], "Item 1A. Risk Factors", "RISKBODY")  # not at the header
    assert sections["1"].text.rstrip().endswith("PART I Item 1A")
    assert sections["1A"].text.rstrip().endswith("PART I Item 1B, 2, 3, 4")


def test_a_title_less_page_header_inside_a_section_is_not_a_boundary() -> None:
    html = annual_report().replace(
        body(prose("MDABODY")),
        body(prose("MDABODY", 2_000))
        + body("PART II Item 7")
        + body(prose("MDASECONDPAGE", 2_000)),
    )

    _, sections = parse_page(page(html))

    assert "MDASECONDPAGE" in sections["7"].text
    assert begins(sections["7"], MDA, "MDABODY")
    assert begins(sections["7A"], MARKET, "MARKETBODY")


def test_a_10q_keeps_part_i_item_2_and_part_ii_item_1a() -> None:
    document = page(
        heading("PART I. FINANCIAL INFORMATION"),
        heading("Item 1. Financial Statements"),
        body(prose("FINANCIALSBODY")),
        heading("Item 2. Management's Discussion and Analysis of Financial Condition"),
        body(prose("MDABODY")),
        heading("Item 3. Quantitative and Qualitative Disclosures About Market Risk"),
        body(prose("MARKETBODY", 1_000)),
        heading("Item 4. Controls and Procedures"),
        body(prose("CONTROLSBODY", 1_000)),
        heading("PART II. OTHER INFORMATION"),
        heading("Item 1. Legal Proceedings"),
        body("LEGALBODY None."),
        heading("Item 1A. Risk Factors"),
        body("RISKBODY There have been no material changes to the risk factors in our Form 10-K."),
        heading("Item 2. Unregistered Sales of Equity Securities and Use of Proceeds"),
        body("SALESBODY None."),
    )

    result, sections = parse_page(document, "10-Q")

    assert set(sections) == {"I.2", "II.1A"}
    assert begins(
        sections["I.2"],
        "Item 2. Management's Discussion and Analysis of Financial Condition",
        "MDABODY",
    )
    assert "CONTROLSBODY" not in sections["I.2"].text
    assert begins(sections["II.1A"], "Item 1A. Risk Factors", "RISKBODY")
    assert "SALESBODY" not in sections["II.1A"].text
    assert is_valid(sections["II.1A"])  # a short statement is a real Item 1A
    assert result.status == "ok"


def test_an_item_that_only_incorporates_by_reference_is_by_reference() -> None:
    html = annual_report().replace(
        body(prose("MDABODY")),
        body("MDABODY The information is incorporated herein by reference to Exhibit 13."),
    )

    result, sections = parse_page(page(html))

    assert statuses(result)["7"] == "by_reference"
    assert "7" not in sections
    assert [w.code for w in warnings_for(result, "7")] == ["by_reference"]
    assert is_valid(sections["1A"])  # the other Items are unaffected
    assert result.status == "partial"


def test_an_item_that_points_into_the_same_document_is_a_pointer() -> None:
    html = annual_report().replace(
        body(prose("MARKETBODY", 2_800)),
        body("MARKETBODY Refer to the Market Risk Management section on pages 119 to 126."),
    )

    result, sections = parse_page(page(html))

    assert statuses(result)["7A"] == "pointer"
    assert "7A" not in sections
    assert [w.code for w in warnings_for(result, "7A")] == ["pointer"]
    assert statuses(result)["7"] == "found"
    assert result.status == "ok"  # 7A is not a required Item


def test_a_missing_item_is_omitted_with_a_warning() -> None:
    document = page(
        heading("Item 1. Business"),
        body(prose("BUSINESSBODY")),
        heading("Item 1A. Risk Factors"),
        body(prose("RISKBODY")),
        heading("Item 1B. Unresolved Staff Comments"),
        body("None."),
    )

    result, sections = parse_page(document)

    assert set(sections) == {"1", "1A"}
    assert statuses(result) == {
        "1": "found",
        "1A": "found",
        "7": "not_found",
        "7A": "not_found",
        "8": "not_found",
    }
    assert [w.code for w in warnings_for(result, "7")] == ["not_found"]
    assert result.status == "partial"


# --- combined headings ----------------------------------------------------------------


def test_items_1_and_2_share_one_heading_and_the_body_goes_to_item_1() -> None:
    document = page(
        heading("Items 1 and 2. Business and Properties"),
        body(prose("BUSINESSBODY")),
        heading("Item 1A. Risk Factors"),
        body(prose("RISKBODY")),
        heading("Item 1B. Unresolved Staff Comments"),
        body("None."),
        heading("Item 7. Management's Discussion and Analysis"),
        body(prose("MDABODY")),
    )

    _, sections = parse_page(document)

    assert is_valid(sections["1"])
    assert begins(sections["1"], "Items 1 and 2. Business and Properties", "BUSINESSBODY")
    assert squash(sections["1"].title) == "businessandproperties"
    assert "2" not in sections  # Item 2 is not one of the Items the parser keeps
    assert begins(sections["1A"], "Item 1A. Risk Factors", "RISKBODY")


def test_items_7_and_7a_share_one_heading_and_7a_is_reported_as_combined() -> None:
    document = page(
        heading("Item 1A. Risk Factors"),
        body(prose("RISKBODY")),
        heading("Item 1B. Unresolved Staff Comments"),
        body("None."),
        heading(
            "Items 7 and 7A. Management's Discussion and Analysis and "
            "Quantitative and Qualitative Disclosures About Market Risk"
        ),
        body(prose("MDABODY", 6_000)),
        heading("Item 8. Financial Statements and Supplementary Data"),
        body(prose("STATEMENTSBODY")),
    )

    result, sections = parse_page(document)

    assert is_valid(sections["7"])
    assert begins(
        sections["7"],
        "Items 7 and 7A. Management's Discussion and Analysis and "
        "Quantitative and Qualitative Disclosures About Market Risk",
        "MDABODY",
    )
    assert "7A" not in sections
    combined = next(item for item in result.items if item.item_code == "7A")
    assert (combined.status, combined.combined_into) == ("combined", "7")
    assert [w.code for w in warnings_for(result, "7A")] == ["combined"]
    assert begins(
        sections["8"], "Item 8. Financial Statements and Supplementary Data", "STATEMENTSBODY"
    )


# --- the title fallback ---------------------------------------------------------------


def headless_filing() -> bytes:
    """No 'Item N' text at all; sections carry only their own titles."""
    return page(
        "<h2>Business</h2>",
        body(prose("BUSINESSBODY")),
        "<h2>Risk Factors</h2>",
        body(prose("RISKBODY")),
        "<h2>Legal Proceedings</h2>",
        body(prose("LEGALBODY", 1_000)),
        "<h2>Management's Discussion and Analysis of Financial Condition "
        "and Results of Operations</h2>",
        body(prose("MDABODY")),
        "<h2>Quantitative and Qualitative Disclosures About Market Risk</h2>",
        body(prose("MARKETBODY", 2_800)),
    )


@STAGE_2_MARK
def test_a_10k_without_item_headings_gets_1a_and_7_by_title() -> None:
    result, sections = parse_page(headless_filing())

    assert is_valid(sections["1A"]) and sections["1A"].parse_method == "section_title"
    assert begins(sections["1A"], "Risk Factors", "RISKBODY")
    assert "LEGALBODY" not in sections["1A"].text
    assert is_valid(sections["7"]) and sections["7"].parse_method == "section_title"
    assert begins(sections["7"], "Management's Discussion and Analysis of Financial", "MDABODY")
    assert "MARKETBODY" not in sections["7"].text
    assert result.status == "ok"


@STAGE_2_MARK
def test_a_10q_without_item_headings_gets_i_2_by_title_but_not_ii_1a() -> None:
    document = page(
        "<h2>Management's Discussion and Analysis of Financial Condition and Results</h2>",
        body(prose("MDABODY")),
        "<h2>Controls and Procedures</h2>",
        body(prose("CONTROLSBODY", 1_000)),
        "<h2>Risk Factors</h2>",
        body("RISKBODY No material changes."),
    )

    _, sections = parse_page(document, "10-Q")

    assert set(sections) == {"I.2"}
    assert sections["I.2"].parse_method == "section_title"
    assert begins(sections["I.2"], "Management's Discussion and Analysis of Financial", "MDABODY")
    assert "CONTROLSBODY" not in sections["I.2"].text


def test_the_title_fallback_is_for_10k_items_1a_and_7_only() -> None:
    _, sections = parse_page(headless_filing())

    assert {"1", "7A", "8"}.isdisjoint(sections)


# --- the rest ---------------------------------------------------------------------------


def test_tables_are_plain_cell_text_in_the_section() -> None:
    table = "<table><tr><td>Revenue</td><td>100</td></tr><tr><td>Costs</td><td>60</td></tr></table>"
    html = annual_report().replace(body(prose("MDABODY")), body(prose("MDABODY", 3_000)) + table)

    _, sections = parse_page(page(html))

    assert "Revenue 100 Costs 60" in sections["7"].text


def test_hidden_content_is_not_part_of_a_section() -> None:
    hidden = '<div style="display:none">HIDDENTEXT</div>'
    html = annual_report().replace(body(prose("RISKBODY")), body(prose("RISKBODY")) + hidden)

    _, sections = parse_page(page(html))

    assert "HIDDENTEXT" not in sections["1A"].text


def test_windows_1252_bytes_are_accepted() -> None:
    html = annual_report().replace("RISKBODY", "RISKBODY it\x92s")
    document = ("<html><body>" + html + "</body></html>").encode("latin-1")

    _, sections = parse_page(document)

    assert begins(sections["1A"], "Item 1A. Risk Factors", "RISKBODY it’s")


def test_the_same_input_gives_equal_results() -> None:
    document = page(annual_report(contents=True))

    assert parse_items(document, "10-K") == parse_items(document, "10-K")


@pytest.mark.parametrize(
    "document", [b"", b"<html></html>", b"plain text, no markup at all", b"\xff\xfe\x00\x01"]
)
@pytest.mark.parametrize("form_type", ["10-K", "10-Q"])
def test_input_without_items_returns_nothing_a_warning_and_status_unsupported(
    document: bytes, form_type: str
) -> None:
    result = parse_items(document, form_type)

    assert result.sections == ()
    assert set(statuses(result).values()) == {"not_found"}
    assert [w.code for w in result.warnings if w.item_code is None] == ["unreadable"]
    assert result.status == "unsupported"
    assert result.form_type == form_type
    assert result.parser_version == PARSER_VERSION


@pytest.mark.parametrize("form_type", ["8-K", "10-K/A", "10-Q/A", "10k", ""])
def test_only_10k_and_10q_are_accepted(form_type: str) -> None:
    with pytest.raises(ValueError, match=re.escape(form_type) if form_type else None):
        parse_items(page(annual_report()), form_type)
