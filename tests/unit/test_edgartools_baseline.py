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


def kinds(label: dict[str, Any], text: str | None) -> list[str]:
    return [kind for kind, _ in baseline.compare_item(label, text)]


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
# The command line
# --------------------------------------------------------------------------------------


def test_an_unknown_fixture_id_is_refused_before_anything_is_parsed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert baseline.main(["no-such-filing"]) == 2

    assert "unknown fixture ids ['no-such-filing']" in capsys.readouterr().err
