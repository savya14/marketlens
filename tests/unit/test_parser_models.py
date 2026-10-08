"""The Item parser's result types (parsers/models.py): the derived status and the invariants."""

from typing import Any

import pytest

from marketlens.ingestion.parsers.models import (
    ITEM_CODES,
    ItemResult,
    ItemStatus,
    ParseResult,
    ParseWarning,
    Section,
)


def section(code: str, start: int = 0, confidence: float = 0.9) -> Section:
    return Section(
        item_code=code,
        title="Title",
        text="x" * 10,
        char_start=start,
        char_end=start + 10,
        char_count=10,
        parse_method="heading",
        parse_confidence=confidence,
    )


def result(form: str, statuses: dict[str, ItemStatus]) -> ParseResult:
    """A result whose Items have the given statuses; Items not named are `not_found`."""
    items = []
    for number, code in enumerate(ITEM_CODES[form]):
        status = statuses.get(code, "not_found")
        items.append(
            ItemResult(
                code,
                status,
                section(code, number * 100) if status == "found" else None,
                "1" if status == "combined" else None,
            )
        )
    return ParseResult(form, tuple(items), (), "test")


# --- status ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("form", "statuses", "expected"),
    [
        ("10-K", {"1": "found", "1A": "found", "7": "found", "7A": "found", "8": "found"}, "ok"),
        ("10-K", {"1A": "found", "7": "found"}, "ok"),  # only 1A and 7 are required
        ("10-K", {"1": "found", "1A": "found", "7": "by_reference"}, "partial"),
        ("10-K", {"1A": "found", "7": "pointer"}, "partial"),
        ("10-K", {"7": "found"}, "partial"),
        ("10-K", {"1": "found"}, "partial"),  # a found Item that is not required still counts
        ("10-K", {"1A": "combined", "7": "combined"}, "unsupported"),
        ("10-K", {}, "unsupported"),
        ("10-Q", {"I.2": "found"}, "ok"),
        ("10-Q", {"I.2": "found", "II.1A": "found"}, "ok"),
        ("10-Q", {"II.1A": "found"}, "partial"),
        ("10-Q", {"I.2": "pointer", "II.1A": "not_found"}, "unsupported"),
        ("10-Q", {}, "unsupported"),
    ],
)
def test_status_comes_from_the_item_statuses(
    form: str, statuses: dict[str, ItemStatus], expected: str
) -> None:
    assert result(form, statuses).status == expected


# --- sections -------------------------------------------------------------------------------


def test_sections_are_the_found_items_in_document_order() -> None:
    # McDonald's puts its MD&A (7) before its Risk Factors (1A): document order, not Item order.
    items = (
        ItemResult("1", "not_found"),
        ItemResult("1A", "found", section("1A", 500)),
        ItemResult("7", "found", section("7", 100)),
        ItemResult("7A", "pointer"),
        ItemResult("8", "found", section("8", 900)),
    )

    parsed = ParseResult("10-K", items, (), "test")

    assert [s.item_code for s in parsed.sections] == ["7", "1A", "8"]
    assert [i.item_code for i in parsed.items] == ["1", "1A", "7", "7A", "8"]


def test_a_result_with_no_found_item_has_no_sections() -> None:
    assert result("10-Q", {}).sections == ()


# --- ItemResult invariants ------------------------------------------------------------------


def test_a_found_item_needs_its_section() -> None:
    with pytest.raises(ValueError, match="section goes with status 'found'"):
        ItemResult("1A", "found")


@pytest.mark.parametrize("status", ["pointer", "by_reference", "not_found"])
def test_only_a_found_item_has_a_section(status: ItemStatus) -> None:
    with pytest.raises(ValueError, match="section goes with status 'found'"):
        ItemResult("1A", status, section("1A"))


def test_a_combined_item_names_the_item_that_got_the_body() -> None:
    assert ItemResult("7A", "combined", combined_into="7").combined_into == "7"
    with pytest.raises(ValueError, match="combined_into goes with 'combined'"):
        ItemResult("7A", "combined")
    with pytest.raises(ValueError, match="combined_into goes with 'combined'"):
        ItemResult("7A", "pointer", combined_into="7")


def test_the_section_is_for_the_same_item() -> None:
    with pytest.raises(ValueError, match="section is for Item 7"):
        ItemResult("1A", "found", section("7"))


def test_a_found_section_is_valid() -> None:
    assert ItemResult("1A", "found", section("1A", confidence=0.5)).status == "found"
    with pytest.raises(ValueError, match=r"confidence >= 0\.5"):
        ItemResult("1A", "found", section("1A", confidence=0.49))


# --- ParseResult invariants -----------------------------------------------------------------


def test_a_result_is_for_10k_or_10q() -> None:
    with pytest.raises(ValueError, match="'8-K'"):
        ParseResult("8-K", (), (), "test")


def test_a_result_has_one_item_per_code_in_order() -> None:
    items = tuple(ItemResult(code, "not_found") for code in ITEM_CODES["10-K"])

    assert ParseResult("10-K", items, (), "test").items == items
    for wrong in (items[:-1], items[::-1], items + items[:1], ()):
        with pytest.raises(ValueError, match="one per 10-K Item code"):
            ParseResult("10-K", wrong, (), "test")
    with pytest.raises(ValueError, match="one per 10-Q Item code"):
        ParseResult("10-Q", items, (), "test")


def test_equal_inputs_give_equal_results() -> None:
    assert result("10-K", {"1A": "found"}) == result("10-K", {"1A": "found"})
    assert result("10-K", {"1A": "found"}) != result("10-K", {"7": "found"})


# --- ParseWarning ---------------------------------------------------------------------------


def test_a_warning_may_carry_offsets_and_a_confidence() -> None:
    warning = ParseWarning("too_short", "1A", 100, 180, 0.3)

    assert (warning.code, warning.item_code) == ("too_short", "1A")
    assert (warning.char_start, warning.char_end, warning.confidence) == (100, 180, 0.3)


def test_a_warning_about_the_document_has_no_item() -> None:
    warning = ParseWarning("unreadable")

    assert warning.item_code is None
    assert warning.char_start is warning.char_end is warning.confidence is None


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"char_start": 5}, "both offsets or neither"),
        ({"char_end": 5}, "both offsets or neither"),
        ({"char_start": 9, "char_end": 5}, "bad warning offsets"),
        ({"char_start": -1, "char_end": 5}, "bad warning offsets"),
        ({"confidence": 1.1}, "outside 0 to 1"),
        ({"confidence": -0.1}, "outside 0 to 1"),
    ],
)
def test_a_malformed_warning_is_refused(kwargs: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ParseWarning("not_found", "7", **kwargs)


def test_a_warning_with_empty_offsets_is_allowed() -> None:
    assert ParseWarning("pointer", "7", 50, 50).char_end == 50
