"""The Item parser (ingestion/parsers/items.py): the 30 fixture filings and a few small pages.

Written before the parser exists, from docs/specs/item-parser.md. While `parse_items` raises
NotImplementedError every test here is an expected failure; delete the `xfail` mark below when the
parser works, and any test that still fails then is a real failure. The fixture tests check each
document against expected_items.yaml. The small-page tests pin one rule each, so a failure on a
20 MB filing can be reproduced on a page you can read. They were not run against any
implementation; if one contradicts the spec, the spec wins and the test is wrong.
"""

# The test data contains typographic quotes and dashes on purpose.
# ruff: noqa: RUF001

import re
import time
from typing import Any

import pytest

from marketlens.ingestion.parsers.items import PARSER_VERSION, parse_items
from marketlens.ingestion.parsers.models import (
    ITEM_CODES,
    REQUIRED_ITEMS,
    VALID_MIN_CONFIDENCE,
    ParseResult,
    Section,
)
from marketlens.ingestion.parsers.text import squash, visible_text
from tests.helpers import FilingDocuments, ItemLabels, locate_label

pytestmark = pytest.mark.xfail(
    raises=NotImplementedError, strict=False, reason="items.py is not written yet"
)

ITEMS = ItemLabels()
LABELS = ITEMS.documents
MAX_SECONDS_PER_FILING = 30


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


def is_valid(section: Section | None) -> bool:
    return section is not None and section.parse_confidence >= VALID_MIN_CONFIDENCE


def titles_match(found: str, expected: str) -> bool:
    a, b = squash(found), squash(expected)
    return a in b or b in a


def length_range(via: str) -> tuple[float, float]:
    """How far char_count may be from the label's `chars`. Boundaries found by title are looser."""
    return (0.8, 1.25) if via == "heading" else (0.5, 2.5)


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
    sections = by_code(result)
    required_valid = all(is_valid(sections.get(code)) for code in REQUIRED_ITEMS[form])
    any_valid = any(is_valid(section) for section in result.sections)
    expected = "ok" if required_valid else "partial" if any_valid else "unsupported"
    return [] if result.status == expected else [f"status {result.status!r}, expected {expected!r}"]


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
    low, high = length_range(label["via"])
    if not low * label["chars"] <= section.char_count <= high * label["chars"]:
        problems.append(f"{section.char_count} characters, labelled about {label['chars']}")
    if squash(label["start"]) not in squash(section.text[:2_000]):
        problems.append(f"does not begin with {label['start']!r}")
    if squash(label["end"]) not in squash(section.text[-1_500:]):
        problems.append(f"does not end with {label['end']!r}")
    located = locate_label(visible, label)
    if located and not (section.char_start <= located[0] and located[1] <= section.char_end):
        problems.append("the labelled body is not inside the returned span")
    return problems


# --------------------------------------------------------------------------------------
# The fixture filings
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("doc_id", sorted(LABELS))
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
        and (found := problems_with_present_item(sections.get(code), label, visible))
    }
    assert not problems, f"{doc_id}: {problems}"


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_pointer_by_reference_and_combined_items_are_not_returned_as_valid(
    doc_id: str, parsed: Parsed
) -> None:
    sections = by_code(parsed.get(doc_id))
    returned = [
        code
        for code, label in LABELS[doc_id]["items"].items()
        if label["status"] in {"pointer", "by_reference", "combined"}
        and is_valid(sections.get(code))
    ]
    assert not returned, f"{doc_id}: Items {returned} have no body of their own but came back valid"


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
    assert order_problems(result) == []
    assert status_problems(result, form) == []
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


@pytest.mark.parametrize("form", ["10-K", "10-Q"])
def test_the_filings_the_labels_expect_to_be_covered_are(form: str, parsed: Parsed) -> None:
    docs = sorted(doc_id for doc_id, document in LABELS.items() if document["form"] == form)
    expected = {doc_id for doc_id in docs if ITEMS.is_covered(doc_id)}
    covered = {doc_id for doc_id in docs if parsed.get(doc_id).status == "ok"}

    if form == "10-K":
        assert covered == expected
        assert len(covered) / len(docs) == 21 / 24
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


def parse_page(document: bytes, form: str = "10-K") -> tuple[ParseResult, dict[str, Section]]:
    """Parse a page and check the rules that hold for every result, whatever the page says."""
    result = parse_items(document, form)
    visible = visible_text(document)
    for section in result.sections:
        assert offset_problems(section, visible) == []
    assert order_problems(result) == []
    assert status_problems(result, form) == []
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
    for code, marker in [
        ("1", "BUSINESSBODY"),
        ("1A", "RISKBODY"),
        ("7", "MDABODY"),
        ("7A", "MARKETBODY"),
        ("8", "STATEMENTSBODY"),
    ]:
        assert sections[code].text.lstrip().startswith(marker), code
        assert is_valid(sections[code]) and sections[code].parse_method == "heading"
    assert "UNRESOLVEDBODY" not in sections["1A"].text  # Item 1B ends it, though 1B is not kept
    assert "NINEBODY" not in sections["8"].text


def test_a_result_with_every_required_item_has_status_ok() -> None:
    result, _ = parse_page(page(annual_report()))

    assert result.status == "ok"
    assert result.parser_version == PARSER_VERSION


def test_the_contents_page_is_skipped() -> None:
    _, sections = parse_page(page(annual_report(contents=True)))

    assert sections["1A"].text.lstrip().startswith("RISKBODY")
    assert "Unresolved Staff Comments" not in sections["1A"].text
    assert sections["7"].text.lstrip().startswith("MDABODY")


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
    assert sections["1A"].text.lstrip().startswith("RISKBODY")
    assert squash(sections["1A"].title) == "riskfactors"


def test_a_heading_split_across_table_cells() -> None:
    split = "<table><tr><td>Item 1A.</td><td>Risk Factors</td></tr></table>" + body(
        prose("RISKBODY")
    )
    html = annual_report().replace(
        heading("Item 1A. Risk Factors") + body(prose("RISKBODY")), split
    )

    _, sections = parse_page(page(html))

    assert sections["1A"].text.lstrip().startswith("RISKBODY")


def test_a_mention_of_an_item_is_not_a_heading() -> None:
    mention = body(
        prose("BUSINESSBODY", 2_500)
        + " For the risks, see Item 1A. Risk Factors, and Part II, Item 7 of this report. "
        + prose("MOREBUSINESS", 1_500)
    )
    html = annual_report().replace(body(prose("BUSINESSBODY")), mention)

    _, sections = parse_page(page(html))

    assert "MOREBUSINESS" in sections["1"].text
    assert sections["1A"].text.lstrip().startswith("RISKBODY")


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
    assert sections["7A"].text.lstrip().startswith("MARKETBODY")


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
    assert sections["I.2"].text.lstrip().startswith("MDABODY")
    assert "CONTROLSBODY" not in sections["I.2"].text
    assert sections["II.1A"].text.lstrip().startswith("RISKBODY")
    assert "SALESBODY" not in sections["II.1A"].text
    assert is_valid(sections["II.1A"])  # a short statement is a real Item 1A
    assert result.status == "ok"


def test_an_item_that_only_incorporates_by_reference_is_not_valid() -> None:
    html = annual_report().replace(
        body(prose("MDABODY")),
        body("MDABODY The information is incorporated herein by reference to Exhibit 13."),
    )

    result, sections = parse_page(page(html))

    assert not is_valid(sections.get("7"))
    assert any(warning.startswith("7:") for warning in result.warnings)
    assert is_valid(sections["1A"])  # the other Items are unaffected
    assert result.status == "partial"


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
    assert any(warning.startswith("7:") for warning in result.warnings)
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

    assert is_valid(sections["1"]) and sections["1"].text.lstrip().startswith("BUSINESSBODY")
    assert squash(sections["1"].title) == "businessandproperties"
    assert "2" not in sections  # Item 2 is not one of the Items the parser keeps
    assert sections["1A"].text.lstrip().startswith("RISKBODY")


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

    assert is_valid(sections["7"]) and sections["7"].text.lstrip().startswith("MDABODY")
    assert "7A" not in sections
    assert any(warning.startswith("7A: combined into 7") for warning in result.warnings)
    assert sections["8"].text.lstrip().startswith("STATEMENTSBODY")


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


def test_a_10k_without_item_headings_gets_1a_and_7_by_title() -> None:
    result, sections = parse_page(headless_filing())

    assert is_valid(sections["1A"]) and sections["1A"].parse_method == "section_title"
    assert sections["1A"].text.lstrip().startswith("RISKBODY")
    assert "LEGALBODY" not in sections["1A"].text
    assert is_valid(sections["7"]) and sections["7"].parse_method == "section_title"
    assert sections["7"].text.lstrip().startswith("MDABODY")
    assert "MARKETBODY" not in sections["7"].text
    assert result.status == "ok"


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
    assert sections["I.2"].text.lstrip().startswith("MDABODY")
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

    assert sections["1A"].text.lstrip().startswith("RISKBODY it’s")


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
    assert result.warnings
    assert result.status == "unsupported"
    assert result.parser_version == PARSER_VERSION


@pytest.mark.parametrize("form_type", ["8-K", "10-K/A", "10-Q/A", "10k", ""])
def test_only_10k_and_10q_are_accepted(form_type: str) -> None:
    with pytest.raises(ValueError, match=re.escape(form_type) if form_type else None):
        parse_items(page(annual_report()), form_type)
