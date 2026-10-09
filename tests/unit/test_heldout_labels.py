"""The held-out label files are well formed and held out.

heldout_items.yaml (10 sections, 2026-10-07) and fresh_heldout_items.yaml (6 sections,
2026-10-08, scored once after the title fallback is built) and fresh2_heldout_items.yaml (6
sections, 2026-10-08, scored once after the index-format, furniture and title fixes). The
documents are in data/raw, not in git, so the anchors were checked against them by hand (each
fits its document exactly once); these tests check what CI can see.
"""

import re
from typing import Any

import pytest
import yaml

from marketlens.ingestion.parsers.models import REQUIRED_ITEMS
from tests.helpers import FILINGS_FIXTURES, FilingDocuments


def _load(name: str) -> list[dict[str, Any]]:
    document = yaml.safe_load((FILINGS_FIXTURES / name).read_text())
    sections: list[dict[str, Any]] = document["sections"]
    return sections


HELDOUT = _load("heldout_items.yaml")
FRESH = _load("fresh_heldout_items.yaml")
FRESH2 = _load("fresh2_heldout_items.yaml")
FRESH3 = _load("fresh3_heldout_items.yaml")
FIELDS = {"accession", "ticker", "form", "filed", "code", "title", "start", "end", "chars", "note"}
FILERS = {"CVX", "DE", "JPM", "SO", "ETN", "GE", "INTC", "MS", "MCD"}  # the title-fallback filers


@pytest.mark.parametrize(
    "label",
    HELDOUT + FRESH + FRESH2 + FRESH3,
    ids=lambda label: f"{label['ticker']}-{label['form']}-{label['code']}",
)
def test_each_heldout_label_has_its_fields(label: dict[str, Any]) -> None:
    assert FIELDS <= set(label) <= FIELDS | {"index_pages"}
    assert re.fullmatch(r"\d{10}-\d{2}-\d{6}", label["accession"])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", label["filed"])
    assert label["code"] in REQUIRED_ITEMS[label["form"]]  # a required Item, found by its title
    assert isinstance(label["chars"], int) and label["chars"] > 0
    assert label["start"].strip() and label["end"].strip() and label["note"].strip()
    if "index_pages" in label:
        assert re.fullmatch(r"\d+(-\d+)?(, \d+(-\d+)?)*", label["index_pages"])


def test_the_heldout_set_is_8_to_10_sections_from_the_title_fallback_filers() -> None:
    assert 8 <= len(HELDOUT) <= 10
    assert {label["ticker"] for label in HELDOUT} <= FILERS
    assert len({(label["accession"], label["code"]) for label in HELDOUT}) == len(HELDOUT)


def test_the_fresh_set_is_6_sections_with_two_10q_mdas_and_new_documents() -> None:
    assert len(FRESH) == 6
    assert {label["ticker"] for label in FRESH} <= FILERS
    assert len({label["ticker"] for label in FRESH}) == 6  # spread: one per filer
    assert sum(label["form"] == "10-Q" and label["code"] == "I.2" for label in FRESH) >= 2
    assert not {label["accession"] for label in FRESH} & {label["accession"] for label in HELDOUT}


def test_the_second_fresh_set_is_new_documents_with_one_mcd_and_one_intc_10q() -> None:
    assert len(FRESH2) == 6
    assert {label["ticker"] for label in FRESH2} <= FILERS
    assert sum(label["ticker"] == "MCD" for label in FRESH2) == 1
    intc = [label for label in FRESH2 if label["ticker"] == "INTC"]
    assert [(label["form"], label["code"]) for label in intc] == [("10-Q", "I.2")]
    others = [label["ticker"] for label in FRESH2 if label["ticker"] not in {"MCD", "INTC"}]
    assert len(others) == 4 and set(others) <= {"GE", "JPM", "SO", "MS", "ETN", "CVX"}
    assert len({(label["accession"], label["code"]) for label in FRESH2}) == 6
    earlier = {label["accession"] for label in HELDOUT + FRESH}
    assert not {label["accession"] for label in FRESH2} & earlier


def test_no_heldout_document_is_a_fixture(filing_documents: FilingDocuments) -> None:
    fixtures = {entry["accession_no"] for entry in filing_documents.entries.values()}

    assert not fixtures & {label["accession"] for label in HELDOUT + FRESH + FRESH2 + FRESH3}


def test_the_third_fresh_set_is_new_documents_for_the_tiebreaker() -> None:
    assert len(FRESH3) == 4
    assert {label["ticker"] for label in FRESH3} <= FILERS
    assert [(label["ticker"], label["form"], label["code"]) for label in FRESH3[:2]] == [
        ("DE", "10-K", "7"),
        ("INTC", "10-Q", "I.2"),
    ]
    assert len({(label["accession"], label["code"]) for label in FRESH3}) == 4
    earlier = {label["accession"] for label in HELDOUT + FRESH + FRESH2}
    assert not {label["accession"] for label in FRESH3} & earlier
