"""tests/helpers.py: how a label is located in a document, with and without deltas."""

from typing import Any

import pytest

from tests.helpers import (
    ITEM_HEADING,
    item_number,
    locate_all,
    locate_label,
    skipped_text,
    uses_heading_anchors,
)

# The contents entry for 1A and the real heading both read "Item 1A. Risk Factors".
TEXT = (
    "Contents Item 1A. Risk Factors 9 Item 1B. Unresolved Staff Comments 20 "
    "Item 1. Business We make things. "
    "Item 1A. Risk Factors We face risks. 14 Item 1B. Unresolved Staff Comments None."
)
HEADING_LABEL: dict[str, Any] = {
    "status": "present",
    "via": "heading",
    "start": "Item 1A. Risk Factors",
    "end": "Item 1B. Unresolved Staff Comments",
}


def label(**fields: Any) -> dict[str, Any]:
    return {**HEADING_LABEL, **fields}


def real_span() -> tuple[int, int]:
    start = TEXT.index("Item 1A. Risk Factors We face")
    return start, TEXT.index("Item 1B. Unresolved Staff Comments None")


def test_a_heading_label_runs_from_the_start_of_one_heading_to_the_start_of_the_next() -> None:
    start, end = real_span()

    assert locate_label(TEXT, label(chars=end - start)) == (start, end)


def test_chars_picks_the_heading_pair_when_the_anchors_also_occur_in_the_contents() -> None:
    contents = (
        TEXT.index("Item 1A. Risk Factors 9"),
        TEXT.index("Item 1B. Unresolved Staff Comments 20"),
    )

    assert locate_label(TEXT, label(chars=contents[1] - contents[0])) == contents
    assert len(locate_all(TEXT, label(chars=contents[1] - contents[0]))) == 1


def test_a_heading_label_that_fits_nowhere_is_none() -> None:
    assert locate_label(TEXT, label(chars=7)) is None
    assert locate_label(TEXT, label(chars=real_span()[1] - real_span()[0], start="Item 9")) is None


def test_a_heading_label_that_fits_twice_says_so() -> None:
    text = "Item 2. A x Item 3. B y Item 2. A x Item 3. B"
    two = {"via": "heading", "start": "Item 2. A", "end": "Item 3. B", "chars": 12}

    assert [(at.start, at.end) for at in locate_all(text, two)] == [(0, 12), (24, 36)]


def test_deltas_move_the_boundaries_off_their_anchors() -> None:
    start, end = real_span()

    shifted = label(chars=end - start - 5, start_delta=3, end_delta=-2)

    assert locate_label(TEXT, shifted) == (start + 3, end - 2)


def test_skipped_text_is_what_a_delta_steps_over_squashed() -> None:
    start, end = real_span()
    fits = locate_all(TEXT, label(chars=end - start - 5, start_delta=3, end_delta=-2))[0]

    # +3 steps over "Ite" at the start; -2 steps back over the "4 " before the next heading
    assert skipped_text(TEXT, fits) == ("ite", "4")


def test_a_delta_of_zero_skips_nothing() -> None:
    start, end = real_span()

    assert skipped_text(TEXT, locate_all(TEXT, label(chars=end - start))[0]) == ("", "")


def test_a_body_label_runs_from_its_start_anchor_to_the_end_of_its_end_anchor() -> None:
    text = "Heading. BODY one two three THE END. Page 14 Next heading"
    body = {"anchors": "body", "start": "BODY one", "end": "THE END.", "chars": 28}

    assert locate_label(text, body) == (9, text.index("THE END.") + len("THE END."))


def test_a_body_label_delta_moves_the_end_past_page_furniture() -> None:
    text = "Heading. BODY one two three THE END. Page 14 Next heading"
    body = {
        "anchors": "body",
        "start": "BODY one",
        "end": "THE END.",
        "chars": 28,
        "end_delta": 9,
    }

    assert locate_label(text, body) == (9, text.index("THE END.") + len("THE END.") + 9)


def test_a_heading_label_marked_anchors_body_is_still_a_body_label() -> None:
    body = {"via": "heading", "anchors": "body", "start": "BODY", "end": "THE END.", "chars": 20}

    assert not uses_heading_anchors(body)
    assert uses_heading_anchors({"via": "heading"})
    assert uses_heading_anchors({"via": "section_title"})  # a title heading is a heading too


@pytest.mark.parametrize(
    ("code", "number"), [("1", "1"), ("1A", "1A"), ("7A", "7A"), ("I.2", "2"), ("II.1A", "1A")]
)
def test_item_number_is_what_the_heading_prints(code: str, number: str) -> None:
    assert item_number(code) == number


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("Item 1A. Risk Factors", "1A"),
        ("ITEM 7. MANAGEMENT", "7"),
        ("Items 1 and 2. Business", "1"),
        ("Item1A", "1A"),
        ("Item 1B, 2, 3, 4 ITEM 1B.", "1B"),
    ],
)
def test_the_item_heading_pattern_reads_the_number(text: str, number: str) -> None:
    found = ITEM_HEADING.match(text)

    assert found is not None and found.group(1).upper() == number


@pytest.mark.parametrize("text", ["see Item 1A", "Part II", "Itemised costs"])
def test_the_item_heading_pattern_wants_the_heading_at_the_offset(text: str) -> None:
    assert ITEM_HEADING.match(text) is None
