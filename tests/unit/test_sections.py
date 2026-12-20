"""The pure parts of ingestion/sections.py: section kinds and Item statuses (spec read-api.md)."""

import pytest

from marketlens.ingestion.parsers.items import parse_items
from marketlens.ingestion.parsers.models import ITEM_CODES
from marketlens.ingestion.sections import SECTION_KINDS, item_statuses, section_kind_for

EXPECTED_KINDS = {
    "1": "business",
    "1A": "risk_factors",
    "7": "mdna",
    "7A": "market_risk",
    "8": "financials",
    "I.2": "mdna",
    "II.1A": "risk_factors",
}


def test_every_item_code_the_parser_returns_has_the_expected_kind() -> None:
    codes = [code for form in ITEM_CODES.values() for code in form]

    assert {code: section_kind_for(code) for code in codes} == EXPECTED_KINDS
    assert set(EXPECTED_KINDS.values()) == set(SECTION_KINDS)  # and no kind is unused


@pytest.mark.parametrize("item_code", ["", "2", "II.2", "i.2", "1a", " 1A", "I.1A"])
def test_a_code_the_parser_does_not_return_raises(item_code: str) -> None:
    with pytest.raises(ValueError, match="no section kind for Item code"):
        section_kind_for(item_code)


def test_a_document_without_items_has_a_status_for_each() -> None:
    assert item_statuses(parse_items(b"<p>Nothing here.</p>", "10-Q")) == {
        "I.2": {"status": "not_found"},
        "II.1A": {"status": "not_found"},
    }


def test_a_combined_item_names_the_item_that_has_its_text() -> None:
    body = " ".join(["Revenue grew in every segment."] * 400)
    document = (
        "<p>Item 1A. Risk Factors</p><p>" + " ".join(["We face risks."] * 400) + "</p>"
        "<p>Items 7 and 7A. Management's Discussion and Analysis and Market Risk</p>"
        f"<p>{body}</p><p>Item 9. Changes in and Disagreements with Accountants</p><p>None.</p>"
    ).encode()

    statuses = item_statuses(parse_items(document, "10-K"))

    assert statuses["7"] == {"status": "found"}
    assert statuses["7A"] == {"status": "combined", "combined_into": "7"}
