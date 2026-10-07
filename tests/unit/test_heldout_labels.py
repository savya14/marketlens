"""tests/fixtures/filings/heldout_items.yaml: the held-out labels are well formed and held out.

The documents are in data/raw, not in git, so the anchors were checked against them by hand (each
fits its document exactly once, 2026-10-07); these tests check what CI can see.
"""

import re
from typing import Any

import pytest
import yaml

from marketlens.ingestion.parsers.models import REQUIRED_ITEMS
from tests.helpers import FILINGS_FIXTURES, FilingDocuments

HELDOUT: list[dict[str, Any]] = yaml.safe_load(
    (FILINGS_FIXTURES / "heldout_items.yaml").read_text()
)["sections"]
FIELDS = {"accession", "ticker", "form", "filed", "code", "title", "start", "end", "chars", "note"}


@pytest.mark.parametrize("label", HELDOUT, ids=lambda label: f"{label['ticker']}-{label['code']}")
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
    filers = {"CVX", "DE", "JPM", "SO", "ETN", "GE", "INTC", "MS", "MCD"}

    assert 8 <= len(HELDOUT) <= 10
    assert {label["ticker"] for label in HELDOUT} <= filers
    assert len({(label["accession"], label["code"]) for label in HELDOUT}) == len(HELDOUT)


def test_no_heldout_document_is_a_fixture(filing_documents: FilingDocuments) -> None:
    fixtures = {entry["accession_no"] for entry in filing_documents.entries.values()}

    assert not fixtures & {label["accession"] for label in HELDOUT}
