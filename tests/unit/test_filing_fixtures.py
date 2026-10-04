"""The compressed filings in tests/fixtures/filings: the set as committed.

Three kinds of test. Integrity: every file is there, intact, and within the size caps. Requirements:
the plan for the set, written as assertions, so a swap that loses a required case fails here.
Content pins: a few facts about the documents themselves, each tied to why the document is in the
set, so replacing a file with a different filing is noticed.
"""

import html
import json
import lzma
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.helpers import FILINGS_FIXTURES, FilingDocuments, ItemLabels

MODERN_NAME = re.compile(r"^[a-z\-]+-\d{8}\.htm$")  # aapl-20240928.htm, the standard iXBRL name
ONE_MB = 1_000_000


@pytest.fixture(scope="module")
def entries(filing_documents: FilingDocuments) -> list[dict[str, Any]]:
    return list(filing_documents.entries.values())


def pick(entries: list[dict[str, Any]], ticker: str, form: str, period: str) -> dict[str, Any]:
    (match,) = [
        e for e in entries if (e["ticker"], e["form"], e["period"]) == (ticker, form, period)
    ]
    return match


_text_cache: dict[str, str] = {}


def text_of(docs: FilingDocuments, doc_id: str) -> str:
    """The document's visible text, lower-cased, with tags removed and whitespace collapsed."""
    if doc_id not in _text_cache:
        raw = docs.read(doc_id).decode("utf-8", "ignore")
        stripped = re.sub(r"<[^>]+>", " ", raw)
        _text_cache[doc_id] = re.sub(r"\s+", " ", html.unescape(stripped)).lower()
    return _text_cache[doc_id]


def count(text: str, pattern: str) -> int:
    return len(re.findall(pattern, text, re.IGNORECASE))


# --------------------------------------------------------------------------------------
# Integrity
# --------------------------------------------------------------------------------------


def test_the_manifest_and_the_labels_name_the_same_documents_and_forms(
    entries: list[dict[str, Any]],
) -> None:
    """The counts are not written here: they follow from selection.yaml (checked below)."""
    labels = ItemLabels().documents

    assert {e["id"]: e["form"] for e in entries} == {
        doc_id: document["form"] for doc_id, document in labels.items()
    }
    assert {e["form"] for e in entries} == {"10-K", "10-Q"}


def test_ids_accessions_and_files_are_unique(entries: list[dict[str, Any]]) -> None:
    for key in ("id", "accession_no", "file", "sha256"):
        assert len({e[key] for e in entries}) == len(entries), key


def test_every_document_decompresses_to_its_recorded_size_and_hash(
    filing_documents: FilingDocuments, entries: list[dict[str, Any]]
) -> None:
    for entry in entries:
        data = filing_documents.read(entry["id"])  # also checks the SHA-256

        assert len(data) == entry["raw_size"], entry["id"]
        assert (FILINGS_FIXTURES / entry["file"]).stat().st_size == entry["xz_size"], entry["id"]


def test_each_file_and_the_whole_set_stay_within_the_size_caps(
    entries: list[dict[str, Any]],
) -> None:
    sizes = [e["xz_size"] for e in entries]

    assert max(sizes) <= ONE_MB  # the pre-commit large-file hook skips this directory
    assert sum(sizes) <= 10 * ONE_MB
    assert sum(e["raw_size"] for e in entries) > 150 * ONE_MB  # these really are the big ones


def test_no_compressed_file_is_left_out_of_the_manifest(entries: list[dict[str, Any]]) -> None:
    on_disk = {path.name for path in FILINGS_FIXTURES.glob("*.htm.xz")}

    assert on_disk == {e["file"] for e in entries}


def test_the_selection_file_and_the_manifest_agree(entries: list[dict[str, Any]]) -> None:
    selection = yaml.safe_load((FILINGS_FIXTURES / "selection.yaml").read_text())

    assert [s["accession_no"] for s in selection] == [e["accession_no"] for e in entries]
    for chosen, built in zip(selection, entries, strict=True):
        assert " ".join(chosen["why"].split()) == built["why"]
        assert chosen["tags"] == built["tags"]


def test_every_document_says_why_it_is_there(entries: list[dict[str, Any]]) -> None:
    for entry in entries:
        assert len(entry["why"]) >= 60, entry["id"]
        assert entry["tags"], entry["id"]


def test_the_manifest_is_valid_json_with_the_documented_fields() -> None:
    rows = json.loads((FILINGS_FIXTURES / "manifest.json").read_text())

    expected = {
        "id", "accession_no", "ticker", "cik", "sector", "form", "filed", "period", "original_name",
        "source_url", "raw_size", "sha256", "file", "xz_size", "filer_prefix", "self_filed",
        "inline_xbrl", "tags", "why",
    }  # fmt: skip
    for row in rows:
        assert set(row) == expected
        assert row["source_url"].startswith("https://www.sec.gov/Archives/edgar/data/")
        assert row["source_url"].endswith("/" + row["original_name"])


# --------------------------------------------------------------------------------------
# The requirements
# --------------------------------------------------------------------------------------


def test_every_filing_year_from_2019_to_2026_is_covered(entries: list[dict[str, Any]]) -> None:
    assert {e["filed"][:4] for e in entries} == {str(year) for year in range(2019, 2027)}


def test_the_set_spans_at_least_nine_sectors(entries: list[dict[str, Any]]) -> None:
    assert len({e["sector"] for e in entries}) >= 9


def test_the_set_spans_many_filers_including_third_party_agents(
    entries: list[dict[str, Any]],
) -> None:
    agents = {e["filer_prefix"] for e in entries if not e["self_filed"]}

    assert len({e["filer_prefix"] for e in entries}) >= 10
    assert len(agents) >= 4  # filing agents, not companies filing for themselves


def test_the_set_mixes_fiscal_year_ends(entries: list[dict[str, Any]]) -> None:
    assert (
        len({e["period"][5:7] for e in entries}) >= 5
    )  # Jan, Mar, May, Jun, Aug, Sep, Nov, Dec...


def test_the_set_has_inline_xbrl_and_older_filings_and_old_file_names(
    entries: list[dict[str, Any]],
) -> None:
    old_names = [e for e in entries if not MODERN_NAME.fullmatch(e["original_name"])]

    assert sum(not e["inline_xbrl"] for e in entries) >= 8
    assert sum(e["inline_xbrl"] for e in entries) >= 15
    assert len(old_names) >= 10


@pytest.mark.parametrize("ticker", ["VZ", "RTX"])
def test_the_tiny_fiscal_2018_10ks_of_vz_and_rtx_are_included(
    entries: list[dict[str, Any]], ticker: str
) -> None:
    entry = pick(entries, ticker, "10-K", "2018-12-31")

    assert entry["raw_size"] < ONE_MB


@pytest.mark.parametrize("ticker", ["JPM", "BAC", "WELL"])
def test_the_largest_10ks_of_jpm_bac_and_well_are_included(
    entries: list[dict[str, Any]], ticker: str
) -> None:
    sizes = [e["raw_size"] for e in entries if e["ticker"] == ticker and e["form"] == "10-K"]

    assert sizes
    assert max(sizes) > 15 * ONE_MB


def test_pms_wrap_10k_is_included(entries: list[dict[str, Any]]) -> None:
    (entry,) = [e for e in entries if e["ticker"] == "PM"]

    assert entry["form"] == "10-K"
    assert "wrap" in entry["original_name"]


def test_berkshire_is_included_in_two_eras(entries: list[dict[str, Any]]) -> None:
    berkshire = [e for e in entries if e["ticker"] == "BRK-B"]
    older, newer = sorted(berkshire, key=lambda e: e["period"])

    assert older["period"] < "2019-06-30" and not older["inline_xbrl"]
    assert newer["period"] > "2023-01-01" and newer["inline_xbrl"]


def test_ge_is_included_before_and_after_its_spin_offs(entries: list[dict[str, Any]]) -> None:
    periods = sorted(e["period"] for e in entries if e["ticker"] == "GE" and e["form"] == "10-K")

    assert periods == ["2018-12-31", "2022-12-31", "2024-12-31"]


def test_there_are_both_a_very_small_and_a_very_large_10q(entries: list[dict[str, Any]]) -> None:
    sizes = [e["raw_size"] for e in entries if e["form"] == "10-Q"]

    assert min(sizes) < ONE_MB
    assert max(sizes) > 15 * ONE_MB


# --------------------------------------------------------------------------------------
# Content pins: each ties a document to the reason it was chosen
# --------------------------------------------------------------------------------------


def test_morgan_stanley_has_no_item_headings(filing_documents: FilingDocuments) -> None:
    for doc_id in ("ms-10k-2019-02-26", "ms-10q-2019-05-03"):
        text = text_of(filing_documents, doc_id)

        assert count(text, r"item\s+1a") == 0, doc_id
        assert count(text, r"\bitem\s+\d+[ab]?\b") <= 3, doc_id


def test_rtx_fiscal_2018_takes_its_items_from_exhibit_13(filing_documents: FilingDocuments) -> None:
    text = text_of(filing_documents, "rtx-10k-2019-02-07")

    assert count(text, r"exhibit 13") >= 5
    assert len(text) < 200_000  # a small document: most of the annual report is not in it


def test_the_ge_filings_straddle_the_spin_offs(filing_documents: FilingDocuments) -> None:
    before = text_of(filing_documents, "ge-10k-2019-02-26")
    after_healthcare = text_of(filing_documents, "ge-10k-2023-02-10")
    after_both = text_of(filing_documents, "ge-10k-2025-02-03")

    assert count(before, "ge vernova") == 0 and count(before, "ge healthcare") <= 5
    assert count(after_healthcare, "ge healthcare") >= 30
    assert count(after_both, "ge vernova") >= 50 and count(after_both, "ge aerospace") >= 50


def test_southern_company_is_one_filing_for_several_registrants(
    filing_documents: FilingDocuments,
) -> None:
    text = text_of(filing_documents, "so-10k-2023-02-16")

    assert count(text, "alabama power") >= 100
    assert count(text, "georgia power") >= 100


def test_intel_names_item_1a_once_and_mastercard_names_items_constantly(
    filing_documents: FilingDocuments,
) -> None:
    intel = text_of(filing_documents, "intc-10k-2026-01-23")
    mastercard = text_of(filing_documents, "ma-10k-2024-02-13")

    assert count(intel, r"item\s+1a") <= 2
    assert count(mastercard, r"\bitem\s+\d+[ab]?\b") >= 150


def test_pms_wrap_is_by_reference_heavy_with_a_normal_item_index(
    filing_documents: FilingDocuments,
) -> None:
    text = text_of(filing_documents, "pm-10k-2019-02-07")

    assert count(text, r"incorporated (?:herein )?by reference") >= 30
    assert re.search(r"item 7\.\s+management.s discussion and analysis", text)


# --------------------------------------------------------------------------------------
# The loader
# --------------------------------------------------------------------------------------


def test_an_unknown_id_is_a_key_error(filing_documents: FilingDocuments) -> None:
    with pytest.raises(KeyError):
        filing_documents.read("no-such-document")


@pytest.fixture
def copy_of_one_document(tmp_path: Path) -> tuple[FilingDocuments, Path, str]:
    doc_id = "hd-10q-2019-05-29"  # the smallest compressed file
    rows = [
        r for r in json.loads((FILINGS_FIXTURES / "manifest.json").read_text()) if r["id"] == doc_id
    ]
    (tmp_path / "manifest.json").write_text(json.dumps(rows))
    target = tmp_path / rows[0]["file"]
    target.write_bytes((FILINGS_FIXTURES / rows[0]["file"]).read_bytes())
    return FilingDocuments(tmp_path), target, doc_id


def test_the_loader_returns_a_good_copy(
    copy_of_one_document: tuple[FilingDocuments, Path, str],
) -> None:
    documents, _, doc_id = copy_of_one_document

    assert documents.read(doc_id).startswith(b"<")


def test_the_loader_refuses_a_corrupted_file(
    copy_of_one_document: tuple[FilingDocuments, Path, str],
) -> None:
    documents, target, doc_id = copy_of_one_document
    data = bytearray(target.read_bytes())
    data[len(data) // 2] ^= 0xFF
    target.write_bytes(bytes(data))

    with pytest.raises(ValueError, match="corrupt"):
        documents.read(doc_id)


def test_the_loader_refuses_a_different_document_under_the_same_name(
    copy_of_one_document: tuple[FilingDocuments, Path, str],
) -> None:
    documents, target, doc_id = copy_of_one_document
    target.write_bytes(lzma.compress(b"<html>some other filing</html>"))

    with pytest.raises(ValueError, match="SHA-256"):
        documents.read(doc_id)
