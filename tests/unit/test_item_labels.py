"""expected_items.yaml against the fixture filings: the labels, not the parser.

These tests pass today and guard the data that tests/unit/test_item_parser.py is checked against: a
re-cut fixture or a mistyped anchor fails here, with the document and Item named, instead of looking
like a parser bug. The field meanings are in the header of expected_items.yaml and in
docs/specs/item-parser.md.
"""

# The labels quote typographic apostrophes from the filings on purpose.
# ruff: noqa: RUF001

import re
from itertools import pairwise
from typing import Any

import pytest

from marketlens.ingestion.parsers.models import ITEM_CODES
from marketlens.ingestion.parsers.text import squash
from tests.helpers import (
    ITEM_HEADING,
    MAX_DELTA_SKIP,
    FilingDocuments,
    ItemLabels,
    item_number,
    locate_all,
    locate_label,
    skipped_text,
)

ITEMS = ItemLabels()
LABELS = ITEMS.documents

STATUSES = {"present", "pointer", "by_reference", "combined", "not_labelled"}
VIAS = {"heading", "section_title"}
SECTION_TITLE_ITEMS = {("10-K", "1A"), ("10-K", "7"), ("10-Q", "I.2")}

# The labels pin these on purpose: each is a hard case chosen in selection.yaml.
BY_REFERENCE_10KS = {"rtx-10k-2019-02-07", "rtx-10k-2020-02-06", "vz-10k-2019-02-15"}
SECTION_TITLE = {
    ("ms-10k-2019-02-26", "1A"),
    ("ms-10k-2019-02-26", "7"),
    ("ge-10k-2019-02-26", "1A"),
    ("ge-10k-2019-02-26", "7"),
    ("ge-10k-2023-02-10", "1A"),
    ("ge-10k-2023-02-10", "7"),
    ("ge-10k-2025-02-03", "1A"),
    ("ge-10k-2025-02-03", "7"),
    ("mcd-10k-2020-02-26", "1A"),
    ("mcd-10k-2020-02-26", "7"),
    ("intc-10k-2026-01-23", "1A"),
    ("intc-10k-2026-01-23", "7"),
    ("jpm-10k-2020-02-25", "7"),
    ("so-10k-2023-02-16", "7"),
    ("ms-10q-2019-05-03", "I.2"),
    ("ge-10q-2024-04-23", "I.2"),
    ("jpm-10q-2019-11-04", "I.2"),
    ("cvx-10k-2026-02-24", "7"),  # the pointer layout: the MD&A title, elsewhere
    ("etn-10k-2026-02-26", "7"),
    ("de-10k-2025-12-18", "7"),
    ("jpm-10k-2020-02-25", "8"),  # required: false; the statements, found by their own block
    ("nvda-10k-2025-02-26", "8"),  # required: false; the same
    ("cvx-10k-2026-02-24", "8"),
    ("etn-10k-2026-02-26", "8"),
    ("de-10k-2025-12-18", "8"),
}
NOT_REQUIRED = {
    ("jpm-10q-2019-11-04", "I.2"),
    ("jpm-10k-2020-02-25", "8"),
    ("nvda-10k-2025-02-26", "8"),
    ("cvx-10k-2026-02-24", "8"),
    ("etn-10k-2026-02-26", "8"),
    ("de-10k-2025-12-18", "8"),
}
# Labels the parser tests do not assert while Savya checks them (see the header of
# expected_items.yaml).
HELD = {("etn-10k-2026-02-26", "7")}  # Eaton gives no MD&A pages: its end waits for Savya

# docs/specs/item-parser.md 4.6, "Ends before": the heading that ends each section found by title.
# A label's end anchor must contain it.
ENDS_BEFORE = {
    ("ge-10k-2019-02-26", "1A"): "LEGAL PROCEEDINGS",
    ("ge-10k-2019-02-26", "7"): "OTHER FINANCIAL DATA",
    ("ge-10k-2023-02-10", "1A"): "LEGAL PROCEEDINGS",
    ("ge-10k-2023-02-10", "7"): "OTHER FINANCIAL DATA",
    ("ge-10k-2025-02-03", "1A"): "LEGAL PROCEEDINGS",
    ("ge-10k-2025-02-03", "7"): "OTHER FINANCIAL DATA",
    ("ge-10q-2024-04-23", "I.2"): "CONTROLS AND PROCEDURES",
    ("intc-10k-2026-01-23", "1A"): "Other Key Information",
    ("intc-10k-2026-01-23", "7"): "Risk Factors",
    ("jpm-10k-2020-02-25", "7"): "Management’s report on internal control",
    ("jpm-10k-2020-02-25", "8"): "Supplementary information",
    ("jpm-10q-2019-11-04", "I.2"): "Consolidated statements of income",
    ("mcd-10k-2020-02-26", "1A"): "LEGAL PROCEEDINGS",
    ("mcd-10k-2020-02-26", "7"): "RISK FACTORS",
    ("ms-10k-2019-02-26", "1A"): "Management’s Discussion and Analysis",
    ("ms-10k-2019-02-26", "7"): "Quantitative and Qualitative Disclosures about Risk",
    ("ms-10q-2019-05-03", "I.2"): "Quantitative and Qualitative Disclosures about Risk",
    ("nvda-10k-2025-02-26", "8"): "Schedule II",
    ("so-10k-2023-02-16", "7"): "FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA",
    ("cvx-10k-2026-02-24", "7"): "Management’s Responsibility for Financial Statements",
    ("cvx-10k-2026-02-24", "8"): "PART IV",
    ("etn-10k-2026-02-26", "7"): "FORWARD-LOOKING STATEMENTS",
    ("etn-10k-2026-02-26", "8"): "MANAGEMENT’S DISCUSSION AND ANALYSIS",
    ("de-10k-2025-12-18", "7"): "STATEMENTS OF CONSOLIDATED INCOME",
    ("de-10k-2025-12-18", "8"): "Index to Exhibits",
}
POINTER = {
    ("cvx-10k-2026-02-24", "7A"),
    ("etn-10k-2026-02-26", "7A"),
    ("de-10k-2025-12-18", "7A"),
    ("pm-10k-2019-02-07", "7A"),
    ("brk-b-10k-2019-02-25", "7A"),
    ("brk-b-10k-2024-02-26", "7A"),
    ("lly-10k-2022-02-23", "7A"),
    ("bac-10k-2021-02-24", "7A"),
    ("so-10k-2023-02-16", "7A"),
    ("jpm-10k-2020-02-25", "7A"),
}


def labelled_items(status: str | None = None) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (doc_id, code, label)
        for doc_id, document in LABELS.items()
        for code, label in document["items"].items()
        if status is None or label["status"] == status
    ]


def docs_of(form: str) -> set[str]:
    return {doc_id for doc_id, document in LABELS.items() if document["form"] == form}


# --------------------------------------------------------------------------------------
# Shape
# --------------------------------------------------------------------------------------


def test_every_fixture_has_a_label_and_nothing_else(filing_documents: FilingDocuments) -> None:
    assert set(LABELS) == set(filing_documents.entries)
    for doc_id, document in LABELS.items():
        assert document["form"] == filing_documents.entries[doc_id]["form"], doc_id


def test_each_document_labels_exactly_its_items() -> None:
    for doc_id, document in LABELS.items():
        assert tuple(document["items"]) == ITEM_CODES[document["form"]], doc_id


@pytest.mark.parametrize(
    ("doc_id", "code", "label"), labelled_items(), ids=lambda v: v if isinstance(v, str) else ""
)
def test_each_label_has_the_fields_its_status_needs(
    doc_id: str, code: str, label: dict[str, Any]
) -> None:
    form = LABELS[doc_id]["form"]
    assert label["status"] in STATUSES
    assert label.get("required", True) in {True, False}
    if label["status"] == "present":
        assert label["via"] in VIAS
        assert label["title"].strip()
        assert isinstance(label["chars"], int) and label["chars"] > 0
        assert label["start"].strip() and label["end"].strip()
        if label["via"] == "section_title" and label.get("required", True):
            assert (form, code) in SECTION_TITLE_ITEMS
    else:
        assert {
            "via",
            "chars",
            "start",
            "end",
            "required",
            "start_delta",
            "end_delta",
            "held",
        }.isdisjoint(label)
    assert "anchors" not in label  # the body convention is gone: every anchor is a heading
    for delta in ("start_delta", "end_delta"):
        assert type(label.get(delta, 0)) is int, delta
    if label.get("held"):
        assert label["status"] == "present"
        assert label["note"].strip()
    if label["status"] == "combined":
        assert label["combined_into"] in ITEM_CODES[form]
        assert ITEM_CODES[form].index(label["combined_into"]) < ITEM_CODES[form].index(code)
    else:
        assert "combined_into" not in label


# --------------------------------------------------------------------------------------
# The anchors are in the documents
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_every_anchor_occurs_in_its_document_with_a_matching_length(
    doc_id: str, filing_documents: FilingDocuments
) -> None:
    text = filing_documents.text(doc_id)
    problems = [
        f"{code}: no start/end pair spans about {label['chars']} characters"
        for code, label in LABELS[doc_id]["items"].items()
        if label["status"] == "present" and locate_label(text, label) is None
    ]
    assert not problems, f"{doc_id}: {problems}"


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_every_label_fits_its_document_in_one_place(
    doc_id: str, filing_documents: FilingDocuments
) -> None:
    """Heading anchors give exact boundaries, so exactly one start and end pair may fit."""
    text = filing_documents.text(doc_id)
    ambiguous = [
        f"{code}: fits {len(locate_all(text, label))} times"
        for code, label in LABELS[doc_id]["items"].items()
        if label["status"] == "present" and len(locate_all(text, label)) != 1
    ]
    assert not ambiguous, f"{doc_id}: {ambiguous}"


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_heading_anchors_are_item_headings_at_their_offsets(
    doc_id: str, filing_documents: FilingDocuments
) -> None:
    """The start anchor is this Item's heading and the end anchor is another Item's heading."""
    text = filing_documents.text(doc_id)
    problems = []
    for code, label in LABELS[doc_id]["items"].items():
        if label["status"] != "present" or label["via"] != "heading":
            continue
        located = locate_all(text, label)[0]
        start, end = (ITEM_HEADING.match(text, at) for at in (located.start_at, located.end_at))
        if start is None or start.group(1).upper() != item_number(code):
            problems.append(
                f"{code}: the start anchor is not the heading of Item {item_number(code)}"
            )
        if end is None:
            problems.append(f"{code}: the end anchor is not an Item heading")
        elif end.group(1).upper() == item_number(code):
            problems.append(f"{code}: the end anchor is this Item's own heading")
    assert not problems, f"{doc_id}: {problems}"


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_title_anchors_are_the_title_and_the_heading_the_spec_says_ends_it(doc_id: str) -> None:
    """A section found by title starts at its title heading and ends at the next heading (4.6)."""
    problems = []
    for code, label in LABELS[doc_id]["items"].items():
        if label["status"] != "present" or label["via"] != "section_title":
            continue
        title, start = squash(label["title"]), squash(label["start"])
        required = label.get(
            "required", True
        )  # the Item 8 and 10-Q labels start at a block, not a title
        if required and title not in start and start not in title:
            problems.append(f"{code}: the start anchor {label['start']!r} is not the title")
        expected = ENDS_BEFORE[(doc_id, code)]
        if squash(expected) not in squash(label["end"]):
            problems.append(f"{code}: the end anchor {label['end']!r} is not {expected!r}")
    assert not problems, f"{doc_id}: {problems}"


def test_the_ends_before_table_names_every_title_label() -> None:
    titled = {
        (doc_id, code)
        for doc_id, code, label in labelled_items("present")
        if label["via"] == "section_title"
    }

    assert titled == set(ENDS_BEFORE)


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_a_nonzero_delta_skips_only_a_little_text(
    doc_id: str, filing_documents: FilingDocuments
) -> None:
    """Deltas are for exceptions. A longer skip is held for review, not written."""
    text = filing_documents.text(doc_id)
    too_long = []
    for code, label in LABELS[doc_id]["items"].items():
        if label["status"] != "present" or not (label.get("start_delta") or label.get("end_delta")):
            continue
        for skipped in skipped_text(text, locate_all(text, label)[0]):
            if len(skipped) > MAX_DELTA_SKIP:
                too_long.append(f"{code}: skips {len(skipped)} characters")
    assert not too_long, f"{doc_id}: {too_long}"


def test_only_the_known_labels_are_held() -> None:
    held = {(doc_id, code) for doc_id, code, label in labelled_items() if label.get("held")}

    assert held == HELD


def test_index_pages_are_printed_page_ranges_on_every_present_label_of_an_index_filing() -> None:
    """`index_pages` copies the filer's own pages. A filing whose Item index covers 1A or I.2 (GE,
    INTC, MCD) has it on every present label; elsewhere a label may have it alone, with a note."""
    page_ranges = re.compile(r"\d+(-\d+)?(, \d+(-\d+)?)*")
    problems = []
    for doc_id, document in LABELS.items():
        items = document["items"]
        with_pages = {code for code, label in items.items() if "index_pages" in label}
        present = {code for code, label in items.items() if label["status"] == "present"}
        item_index = bool(with_pages & {"1A", "I.2"})
        if item_index and with_pages != present:
            problems.append(
                f"{doc_id}: index_pages on {sorted(with_pages)}, present {sorted(present)}"
            )
        for code in with_pages:
            label = items[code]
            if label["status"] != "present":
                problems.append(f"{doc_id} {code}: index_pages on a label that is not present")
            if not item_index and not label.get("note", "").strip():
                problems.append(f"{doc_id} {code}: index_pages outside an Item index needs a note")
            if not isinstance(label["index_pages"], str) or not page_ranges.fullmatch(
                label["index_pages"]
            ):
                problems.append(f"{doc_id} {code}: {label['index_pages']!r} is not page ranges")
    assert not problems, problems


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_heading_anchors_are_titled_headings_not_running_headers(
    doc_id: str, filing_documents: FilingDocuments
) -> None:
    """A title-less running header ("Item 1A", "Item 1B, 2, 3, 4") is never an anchor (4.2)."""
    problems = []
    for code, label in LABELS[doc_id]["items"].items():
        if label["status"] != "present":
            continue
        for side in ("start", "end"):
            anchor = label[side]
            heading = ITEM_HEADING.match(anchor)
            rest = anchor[heading.end() :] if heading else anchor
            if sum(ch.isalpha() for ch in rest) < 3:
                problems.append(f"{code}: the {side} anchor {anchor!r} has no title")
    assert not problems, f"{doc_id}: {problems}"


@pytest.mark.parametrize("doc_id", sorted(LABELS))
def test_the_bodies_of_one_document_do_not_overlap(
    doc_id: str, filing_documents: FilingDocuments
) -> None:
    text = filing_documents.text(doc_id)
    spans = sorted(
        (found, code)
        for code, label in LABELS[doc_id]["items"].items()
        if label["status"] == "present" and (found := locate_label(text, label)) is not None
    )
    for ((_, earlier_end), earlier), ((later_start, _), later) in pairwise(spans):
        assert earlier_end <= later_start, f"{doc_id}: Item {earlier} runs into Item {later}"


# --------------------------------------------------------------------------------------
# What the labels say about the hard cases
# --------------------------------------------------------------------------------------


def test_every_10k_has_a_risk_factors_body() -> None:
    for doc_id, code, label in labelled_items():
        if code == "1A" and LABELS[doc_id]["form"] == "10-K":
            assert label["status"] == "present", doc_id


def test_the_by_reference_filings_have_no_item_7_7a_or_8_of_their_own() -> None:
    for doc_id in BY_REFERENCE_10KS:
        items = LABELS[doc_id]["items"]
        assert [items[code]["status"] for code in ("7", "7A", "8")] == ["by_reference"] * 3
        assert items["1"]["status"] == items["1A"]["status"] == "present"


def test_a_combined_heading_gives_its_body_to_the_lowest_item() -> None:
    items = LABELS["cop-10k-2021-02-16"]["items"]

    assert items["1"]["status"] == "present" and items["1"]["via"] == "heading"
    assert "Items 1 and 2" in items["1"]["note"]
    assert not any(label["status"] == "combined" for _, _, label in labelled_items())


def test_only_the_known_filings_need_the_section_title_fallback() -> None:
    found = {
        (doc_id, code)
        for doc_id, code, label in labelled_items()
        if label.get("via") == "section_title"
    }
    assert found == SECTION_TITLE


def test_only_the_known_items_are_pointers() -> None:
    found = {(doc_id, code) for doc_id, code, _ in labelled_items("pointer")}
    assert found == POINTER


def test_not_labelled_items_are_never_a_required_item() -> None:
    for doc_id, code, _ in labelled_items("not_labelled"):
        if LABELS[doc_id]["form"] == "10-K":
            assert code in {"1", "7A", "8"}, (doc_id, code)
        else:
            assert code == "II.1A", (doc_id, code)


def test_only_the_known_labels_are_marked_not_required() -> None:
    found = {(doc_id, code) for doc_id, code, label in labelled_items() if "required" in label}

    assert found == NOT_REQUIRED
    for doc_id, code in NOT_REQUIRED:
        label = LABELS[doc_id]["items"][code]
        assert label["status"] == "present" and label["required"] is False, (doc_id, code)
        assert label["note"].strip(), f"{doc_id} {code}: say why it is not required"


def test_a_not_labelled_item_has_no_anchors() -> None:
    for doc_id, code, label in labelled_items("not_labelled"):
        assert set(label) == {"status"}, (doc_id, code)


def test_the_labels_expect_every_10k_but_the_by_reference_ones_to_be_covered() -> None:
    covered = {doc_id for doc_id in docs_of("10-K") if ITEMS.is_covered(doc_id)}

    assert docs_of("10-K") - covered == BY_REFERENCE_10KS


def test_the_labels_expect_every_10q_but_jpms_to_be_covered() -> None:
    covered = {doc_id for doc_id in docs_of("10-Q") if ITEMS.is_covered(doc_id)}

    assert docs_of("10-Q") - covered == {"jpm-10q-2019-11-04"}  # not required, so a miss


def test_part_ii_item_1a_is_a_short_statement_wherever_it_has_a_heading() -> None:
    lengths = {
        doc_id: label["chars"]
        for doc_id, code, label in labelled_items("present")
        if code == "II.1A"
    }
    assert set(lengths) == {
        "hd-10q-2019-05-29",
        "cost-10q-2024-12-19",
        "jpm-10q-2019-11-04",
        "so-10q-2026-07-30",
    }
    assert max(lengths.values()) < 1_000


def test_the_status_the_parser_must_give_follows_the_label() -> None:
    assert ITEMS.expected_status("pm-10k-2019-02-07", "1A") == "found"
    assert ITEMS.expected_status("pm-10k-2019-02-07", "7A") == "pointer"
    assert ITEMS.expected_status("rtx-10k-2019-02-07", "7") == "by_reference"
    assert ITEMS.expected_status("jpm-10q-2019-11-04", "I.2") is None  # present, not required
    assert ITEMS.expected_status("ge-10k-2019-02-26", "1") is None  # not labelled
    assert ITEMS.expected_status("nvda-10k-2025-02-26", "8") is None  # present, not required


def test_the_labels_assert_a_status_for_all_but_the_unasserted_ones() -> None:
    for doc_id, code, label in labelled_items():
        expected = ITEMS.expected_status(doc_id, code)
        if label["status"] == "present":
            unasserted = (doc_id, code) in NOT_REQUIRED | HELD
            assert expected == (None if unasserted else "found"), (doc_id, code)
        elif label["status"] == "not_labelled":
            assert expected is None, (doc_id, code)
        else:
            assert expected == label["status"], (doc_id, code)


def test_only_the_by_reference_filings_have_by_reference_items() -> None:
    found = {(doc_id, code) for doc_id, code, _ in labelled_items("by_reference")}

    assert found == {(doc_id, code) for doc_id in BY_REFERENCE_10KS for code in ("7", "7A", "8")}


def test_part_ii_item_1a_has_no_title_fallback() -> None:
    for doc_id in ("ms-10q-2019-05-03", "ge-10q-2024-04-23"):
        assert LABELS[doc_id]["items"]["II.1A"]["status"] == "not_labelled"
