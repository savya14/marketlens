"""scripts/edgartools_baseline.py: the comparison logic, without edgartools.

The script imports edgartools only when it parses a document, so everything here runs in CI, where
the `baseline` dependency group is not installed.
"""

import importlib.util
import sys
from types import ModuleType
from typing import Any

import pytest

from marketlens.ingestion.parsers.models import ITEM_CODES
from marketlens.ingestion.parsers.text import squash
from tests.helpers import ROOT

SCRIPT = ROOT / "scripts" / "edgartools_baseline.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("edgartools_baseline", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


baseline = load_script()

LABEL: dict[str, Any] = {  # anchors are body text, as in an `anchors: body` label
    "status": "present",
    "via": "heading",
    "anchors": "body",
    "title": "Risk Factors",
    "chars": 1_000,
    "start": "We face many risks",
    "end": "and other risks as well.",
}


def kinds(label: dict[str, Any], text: str | None, span: Any = None) -> list[str]:
    return [kind for kind, _ in baseline.compare_item(label, text, span)]


def body(length: int = 1_000) -> str:
    middle = "x " * ((length - len(LABEL["start"]) - len(LABEL["end"])) // 2)
    return f"{LABEL['start']} {middle}{LABEL['end']}"


def test_importing_the_script_does_not_import_edgartools() -> None:
    assert (
        "edgar" not in sys.modules or "edgar" in sys.modules
    )  # may be present if another run loaded it
    assert not hasattr(baseline, "edgar")


def test_every_item_code_has_a_place_in_edgartools() -> None:
    for form, codes in ITEM_CODES.items():
        assert set(baseline.EDGARTOOLS_ITEMS[form]) == set(codes)


def test_our_codes_map_to_edgartools_parts_and_items() -> None:
    assert baseline.EDGARTOOLS_ITEMS == {
        "10-K": {
            "1": ("I", "1"),
            "1A": ("I", "1A"),
            "7": ("II", "7"),
            "7A": ("II", "7A"),
            "8": ("II", "8"),
        },
        "10-Q": {"I.2": ("I", "2"), "II.1A": ("II", "1A")},
    }


# --------------------------------------------------------------------------------------
# compare_item
# --------------------------------------------------------------------------------------


def test_a_matching_present_item_has_no_disagreement() -> None:
    assert baseline.compare_item(LABEL, body()) == []


@pytest.mark.parametrize("text", [None, "", "   "])
def test_a_present_item_with_no_text_is_missing(text: str | None) -> None:
    assert kinds(LABEL, text) == ["missing"]


@pytest.mark.parametrize("length", [400, 2_500])
def test_a_length_outside_half_to_double_is_reported(length: int) -> None:
    assert "length" in kinds(LABEL, body(length))


def test_lengths_inside_half_to_double_are_accepted() -> None:
    assert baseline.compare_item(LABEL, body(600)) == []
    assert baseline.compare_item(LABEL, body(1_900)) == []


def test_a_start_that_is_late_in_the_text_is_reported_with_where_it_is() -> None:
    label = {**LABEL, "chars": 3_000}
    text = "y " * 1_100 + body(1_000)  # our start is about 2,200 characters in, past the window

    results = dict(baseline.compare_item(label, text))

    assert set(results) == {"start"}
    assert "found" in results["start"]


def test_a_start_that_is_nowhere_in_the_text_says_so() -> None:
    text = "A different section. " + "x " * 500 + LABEL["end"]

    results = dict(baseline.compare_item(LABEL, text))

    assert results["start"].endswith("not anywhere in its text")


def test_a_different_end_is_reported() -> None:
    text = body() + " " + "trailing words " * 200

    assert "end" in kinds(LABEL, text)


def test_a_heading_label_is_compared_on_length_only() -> None:
    label = {key: value for key, value in LABEL.items() if key != "anchors"}
    label |= {"start": "Item 1A. Risk Factors", "end": "Item 1B. Next"}

    assert baseline.compare_item(label, "Risk Factors " + "x " * 480) == []  # no heading anchors
    assert kinds(label, "x " * 100) == ["length"]
    assert kinds({**label, "anchors": "body"}, "x " * 500) == ["start", "end"]  # body anchors


def test_a_located_heading_label_is_compared_by_its_boundaries_not_its_length() -> None:
    label = {key: value for key, value in LABEL.items() if key != "anchors"}
    label |= {"start": "Item 1A. Risk Factors", "end": "Item 1B. Next"}
    short = "x " * 100  # a length the length check would report

    assert kinds(label, short, baseline.Span(1_000, 5_000, (1_000, 5_000))) == []
    assert kinds(label, short, baseline.Span(1_000, 5_000, (700, 5_000))) == ["start"]


def test_a_heading_label_whose_text_is_not_located_is_unlocated_and_compared_on_length() -> None:
    label = {key: value for key, value in LABEL.items() if key != "anchors"}
    not_found = baseline.Span(1_000, 5_000, None)

    assert kinds(label, "x " * 500, not_found) == ["unlocated"]
    assert kinds(label, "x " * 100, not_found) == ["length", "unlocated"]


def test_anchors_are_compared_without_punctuation_or_case() -> None:
    text = "WE FACE MANY RISKS " + "x " * 450 + "AND OTHER RISKS, AS WELL"

    assert baseline.compare_item(LABEL, text) == []


@pytest.mark.parametrize("status", ["pointer", "by_reference"])
def test_a_long_body_for_a_pointer_is_reported(status: str) -> None:
    label = {"status": status, "title": "MD&A"}

    assert kinds(label, "x " * 2_000) == ["body_for_pointer"]
    assert kinds(label, "short pointer text") == []
    assert kinds(label, None) == []


def test_a_not_labelled_item_is_reported_only_when_edgartools_finds_a_lot() -> None:
    label = {"status": "not_labelled"}

    assert kinds(label, "x " * 2_000) == ["not_labelled_found"]
    assert kinds(label, "x " * 100) == []
    assert kinds(label, None) == []


# --------------------------------------------------------------------------------------
# compare_document, pick_section, anchor_note
# --------------------------------------------------------------------------------------


def test_items_that_are_not_asserted_are_marked_info() -> None:
    items = {
        "1A": LABEL,
        "7": {"status": "not_labelled"},
        "I.2": {**LABEL, "required": False},
    }
    texts: dict[str, str | None] = {"1A": None, "7": "x " * 2_000, "I.2": None}

    found = baseline.compare_document("doc", items, texts)

    assert [(d.code, d.kind) for d in found] == [
        ("1A", "missing"),
        ("7", "info:not_labelled_found"),
        ("I.2", "info:missing"),
    ]
    assert {d.doc_id for d in found} == {"doc"}


def test_the_spans_reach_the_items_they_belong_to() -> None:
    heading = {key: value for key, value in LABEL.items() if key != "anchors"}
    spans = {"1A": baseline.Span(0, 100, (500, 600))}

    found = baseline.compare_document("doc", {"1A": heading}, {"1A": "x " * 500}, spans)

    assert [d.kind for d in found] == ["start", "end"]


def test_an_item_edgartools_did_not_return_at_all_counts_as_no_text() -> None:
    found = baseline.compare_document("doc", {"1A": LABEL}, {})

    assert [d.kind for d in found] == ["missing"]


class FakeSection:
    def __init__(self, part: str, item: str) -> None:
        self.part, self.item = part, item


def test_a_section_is_found_by_its_key() -> None:
    wanted = FakeSection("?", "?")  # its attributes say nothing, so only the key can find it

    assert baseline.pick_section({"part_ii_item_1a": wanted}, "II", "1A") is wanted


def test_a_section_is_found_by_part_and_item_when_the_key_differs() -> None:
    wanted = FakeSection("II", "7")

    assert baseline.pick_section({"Item 7": wanted}, "II", "7") is wanted
    assert baseline.pick_section({"Item 7": wanted}, "II", "8") is None
    assert baseline.pick_section({}, "I", "1") is None


def test_the_anchor_note_says_where_the_anchor_is() -> None:
    assert baseline.anchor_note("Risk Factors", "Intro. RISK, factors follow.").startswith("found")
    assert baseline.anchor_note("Risk Factors", "Nothing here.").endswith(
        "not anywhere in its text"
    )


# --------------------------------------------------------------------------------------
# Locating edgartools' text in ours, and its boundaries against ours
# --------------------------------------------------------------------------------------

# Words that never repeat, so any window of their squashed text occurs once.
SECTION = " ".join(f"Word{n}q" for n in range(300))
DOCUMENT = f"Contents page. {SECTION} The next section, not in the Item."


def test_a_squashed_offset_counts_the_letters_and_digits_before_it() -> None:
    assert baseline.squashed_offset("A-b c", 3) == 2
    assert baseline.squashed_offset("A-b c", 0) == 0


def test_find_once_finds_only_a_needle_that_occurs_once() -> None:
    assert baseline.find_once("abcabd", "abd") == 3
    assert baseline.find_once("abcabd", "ab") is None
    assert baseline.find_once("abcabd", "xyz") is None


def test_edgartools_text_is_located_ignoring_case_and_punctuation() -> None:
    start = DOCUMENT.index(SECTION)
    expected = (
        baseline.squashed_offset(DOCUMENT, start),
        baseline.squashed_offset(DOCUMENT, start + len(SECTION)),
    )
    rendered = "| " + SECTION.upper().replace(" ", " | ") + " |"  # as a Markdown table

    assert baseline.locate_text(squash(DOCUMENT), rendered) == expected


def test_a_smaller_window_is_tried_when_the_first_200_characters_are_not_ours() -> None:
    words = SECTION.split()
    text = " ".join([*words[:15], "Inserted", *words[15:]])  # about 120 squashed characters in

    found = baseline.locate_text(squash(DOCUMENT), text)

    assert found is not None
    assert found[0] == baseline.squashed_offset(DOCUMENT, DOCUMENT.index(SECTION))


def test_text_that_cannot_be_placed_once_is_not_located() -> None:
    squashed = squash(DOCUMENT)
    words = SECTION.split()

    assert baseline.locate_text(squash(DOCUMENT + SECTION), SECTION) is None  # occurs twice
    assert baseline.locate_text(squashed, "Word1q Word2q") is None  # shorter than every window
    assert baseline.locate_text(squashed, "Something else entirely. " * 20) is None
    back_to_front = " ".join(words[200:] + words[:100])  # its end comes before its start
    assert baseline.locate_text(squashed, back_to_front) is None


HEADINGS = {"start": "Item 7. MD&A", "end": "Item 8. Statements"}  # 8 and 15 squashed


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        ((1_000, 5_000), []),  # exactly ours
        ((1_208, 4_800), []),  # left out the heading and 200 of furniture; ended 200 early
        ((1_000, 5_015), []),  # took in the next heading
        ((800, 5_000), []),  # took in 200 of furniture in front of our heading
        ((799, 5_000), ["start"]),
        ((1_209, 5_000), ["start"]),
        ((1_000, 4_799), ["end"]),
        ((1_000, 5_016), ["end"]),
    ],
)
def test_boundaries_agree_within_the_headings_and_200_of_furniture(
    found: tuple[int, int], expected: list[str]
) -> None:
    span = baseline.Span(1_000, 5_000, found)

    problems = baseline.boundary_problems(HEADINGS, span)

    assert [kind for kind, _ in problems] == expected


def test_a_boundary_problem_says_how_far_off_it_is() -> None:
    problems = dict(baseline.boundary_problems(HEADINGS, baseline.Span(1_000, 5_000, (700, 5_400))))

    assert problems["start"].startswith("starts -300 from ours")
    assert problems["end"].startswith("ends +400 from ours")
    assert baseline.offsets(baseline.Span(1_000, 5_000, (700, 5_400))) == "-300 +400"


def test_spans_are_made_for_present_heading_labels_that_edgartools_has_text_for() -> None:
    heading = {key: value for key, value in LABEL.items() if key != "anchors"}
    items = {
        "1A": heading,
        "7": heading,  # edgartools has no text for it
        "7A": {"status": "pointer"},
        "8": LABEL,  # body anchors
    }
    texts = {"1A": SECTION, "7": None, "7A": "x " * 2_000, "8": SECTION}
    start = DOCUMENT.index(SECTION)

    def locate(text: str, label: dict[str, Any]) -> tuple[int, int]:
        return start, start + len(SECTION)

    spans = baseline.document_spans(DOCUMENT, items, texts, locate)

    assert set(spans) == {"1A"}
    ours = (spans["1A"].start, spans["1A"].end)
    assert spans["1A"].found == ours == baseline.locate_text(squash(DOCUMENT), SECTION)


# --------------------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------------------


def test_an_unknown_fixture_id_is_refused_before_anything_is_parsed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert baseline.main(["no-such-filing"]) == 2

    assert "unknown fixture ids ['no-such-filing']" in capsys.readouterr().err
