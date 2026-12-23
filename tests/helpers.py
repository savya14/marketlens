"""Shared test helpers: paths and the fixture loaders. Import from here, not from conftest."""

import hashlib
import importlib.util
import json
import lzma
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest.mock import patch

import yaml

from marketlens.ingestion.fiscal import (
    FiscalLabel,
    LabelledFiling,
    label_from_facts,
    repair_quarter_labels,
)
from marketlens.ingestion.metrics import FilingRow, IdentifiedFact
from marketlens.ingestion.parsers.models import REQUIRED_ITEMS, ItemStatus
from marketlens.ingestion.parsers.text import squash, visible_text

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.yml"
SEC_FIXTURES = ROOT / "tests" / "fixtures" / "sec"
FILINGS_FIXTURES = ROOT / "tests" / "fixtures" / "filings"


def load_script(name: str) -> ModuleType:
    """Import scripts/<name>.py, which is not a package, to test its functions."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_locustfile() -> ModuleType:
    """Import load/locustfile.py with stand-ins for Locust and gevent.

    Neither is installed for the tests, and importing the real ones would replace Python's sockets
    and threads in this process.
    """
    listener = SimpleNamespace(add_listener=lambda function: function)
    locust, gevent = ModuleType("locust"), ModuleType("gevent")
    vars(locust).update(
        FastHttpUser=object,
        events=SimpleNamespace(test_start=listener, usage_monitor=listener, quitting=listener),
        task=lambda function: function,
    )
    vars(gevent).update(sleep=lambda seconds: None, spawn_later=lambda seconds, function: None)
    spec = importlib.util.spec_from_file_location("locustfile", ROOT / "load" / "locustfile.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"locust": locust, "gevent": gevent}):
        spec.loader.exec_module(module)
    return module


@dataclass(frozen=True)
class SecFixtures:
    """Trimmed copies of real SEC responses for one company, plus one hand-made filing.

    The company is whichever one the `submissions_CIK*.json` file names. The submissions
    page is stored under the name the SEC gave it in `filings.files`.
    """

    cik: int
    ticker_map: bytes
    submissions: bytes
    page_name: str
    page: bytes
    company_facts: bytes
    document: bytes

    @property
    def cik10(self) -> str:
        return f"{self.cik:010d}"

    def json(self, body: bytes) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(body)
        return loaded


def load_sec_fixtures() -> SecFixtures:
    submissions_files = sorted(SEC_FIXTURES.glob("submissions_CIK*.json"))
    assert len(submissions_files) == 1, f"expected one submissions_CIK*.json in {SEC_FIXTURES}"
    submissions_path = submissions_files[0]
    cik = int(submissions_path.stem.removeprefix("submissions_CIK"))
    submissions = submissions_path.read_bytes()
    page_name = json.loads(submissions)["filings"]["files"][0]["name"]
    return SecFixtures(
        cik=cik,
        ticker_map=(SEC_FIXTURES / "company_tickers.json").read_bytes(),
        submissions=submissions,
        page_name=page_name,
        page=(SEC_FIXTURES / page_name).read_bytes(),
        company_facts=(SEC_FIXTURES / f"companyfacts_CIK{cik:010d}.json").read_bytes(),
        document=(SEC_FIXTURES / "sample_filing.htm").read_bytes(),
    )


class FilingDocuments:
    """The 30 compressed filings in tests/fixtures/filings, read back byte for byte.

    `read(id)` decompresses one document and checks its SHA-256 against manifest.json, so a
    corrupted or swapped file fails loudly instead of changing what a parser test sees. Ids look
    like `rtx-10k-2019-02-07`; `entries` has the manifest rows (sector, filer, why, ...) by id.
    """

    def __init__(self, directory: Path = FILINGS_FIXTURES) -> None:
        self._directory = directory
        manifest = json.loads((directory / "manifest.json").read_text())
        self.entries: dict[str, dict[str, Any]] = {row["id"]: row for row in manifest}
        self._cache: dict[str, bytes] = {}
        self._text: dict[str, str] = {}

    def read(self, doc_id: str) -> bytes:
        if doc_id not in self._cache:
            entry = self.entries[doc_id]  # KeyError for an unknown id
            try:
                data = lzma.decompress((self._directory / entry["file"]).read_bytes())
            except lzma.LZMAError as exc:
                raise ValueError(f"{doc_id}: the compressed file is corrupt ({exc})") from exc
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError(
                    f"{doc_id}: the document does not match its SHA-256 in the manifest"
                )
            self._cache[doc_id] = data
        return self._cache[doc_id]

    def text(self, doc_id: str) -> str:
        """`visible_text` of one document, computed once per session."""
        if doc_id not in self._text:
            self._text[doc_id] = visible_text(self.read(doc_id))
        return self._text[doc_id]


class ItemLabels:
    """tests/fixtures/filings/expected_items.yaml: what the Item parser must find in each fixture.

    `documents[id]` is `{"form": "10-K", "items": {"1A": {"status": "present", ...}, ...}}`. The
    file's header and docs/specs/item-parser.md define the fields.
    """

    def __init__(self, path: Path = FILINGS_FIXTURES / "expected_items.yaml") -> None:
        self.documents: dict[str, dict[str, Any]] = yaml.safe_load(path.read_text())["documents"]

    def expected_status(self, doc_id: str, code: str) -> ItemStatus | None:
        """The status the parser must give this Item, or None when the labels do not assert one.

        `present` must be found unless `required: false`; the other statuses name themselves.
        Anything else (`not_labelled`, an unrequired `present`, a `held` label) is not asserted.
        """
        label = self.documents[doc_id]["items"][code]
        status: str = label["status"]  # a str, so the patterns below narrow it to ItemStatus
        match status:
            case "present" if label.get("required", True) and not label.get("held", False):
                return "found"
            case "pointer" | "by_reference" | "combined" as status:
                return status
            case _:
                return None

    def is_covered(self, doc_id: str) -> bool:
        """Whether the labels expect every required Item of this filing to come back valid."""
        document = self.documents[doc_id]
        return all(
            document["items"][code]["status"] == "present"
            and document["items"][code].get("required", True)
            for code in REQUIRED_ITEMS[document["form"]]
        )


# An Item heading as the parser must read it: "Item 1A", "ITEM 7.", "Items 1 and 2". The group is
# the Item number. `via: heading` labels are checked against this at the offset of each anchor.
ITEM_HEADING = re.compile(r"Items?\s*(\d{1,2}[A-C]?)\b", re.IGNORECASE)

# A nonzero delta may skip at most this much text. A larger one is held for review, not written.
MAX_DELTA_SKIP = 200


def item_number(code: str) -> str:
    """The number printed in an Item heading for one of our codes: `I.2` is 2, `II.1A` is 1A."""
    return code.rpartition(".")[2]


@dataclass(frozen=True)
class Located:
    """One place a label fits in a document: the boundaries, and where its anchors sit."""

    start: int  # the section's start boundary: anchor position plus `start_delta`
    end: int  # the section's end boundary (exclusive): anchor position plus `end_delta`
    start_at: int  # index of the start anchor's first character
    end_at: int  # index of the end anchor's first character


def _occurrences(text: str, needle: str) -> Iterator[int]:
    at = text.find(needle)
    while at != -1:
        yield at
        at = text.find(needle, at + 1)


def locate_all(text: str, label: dict[str, Any]) -> list[Located]:
    """Every place in `text` where the label fits.

    The anchors are headings (docs/specs/item-parser.md, 4.3 and 4.6): this section's heading and
    the next section's. The boundaries are the starts of the two anchors (each plus its delta) and
    the distance between them is exactly the label's `chars`; a label should fit once. `text` is
    the document's `visible_text`.
    """
    start_delta, end_delta = label.get("start_delta", 0), label.get("end_delta", 0)
    found: list[Located] = []
    for start_at in _occurrences(text, label["start"]):
        for end_at in _occurrences(text, label["end"]):
            start, end = start_at + start_delta, end_at + end_delta
            if end - start == label["chars"]:
                found.append(Located(start, end, start_at, end_at))
    return found


def locate_label(text: str, label: dict[str, Any]) -> tuple[int, int] | None:
    """The boundaries of a labelled section in `text`: (start, end), or None if it does not fit."""
    found = locate_all(text, label)
    return (found[0].start, found[0].end) if found else None


def skipped_text(text: str, located: Located) -> tuple[str, str]:
    """The text each nonzero delta steps over, squashed: (at the start, at the end).

    A delta moves a boundary away from its anchor, so the text between them is what it skips. A
    zero delta skips nothing.
    """
    start_skip = text[min(located.start_at, located.start) : max(located.start_at, located.start)]
    end_skip = text[min(located.end_at, located.end) : max(located.end_at, located.end)]
    return squash(start_skip), squash(end_skip)


# --------------------------------------------------------------------------------------
# Company facts of the metric resolver (docs/specs/xbrl-facts.md 9.2)
# --------------------------------------------------------------------------------------


def load_facts_fixture(ticker: str) -> dict[str, Any]:
    """tests/fixtures/sec/companyfacts_<TICKER>.json.xz, trimmed from the real payload."""
    path = SEC_FIXTURES / f"companyfacts_{ticker}.json.xz"
    data: dict[str, Any] = json.loads(lzma.decompress(path.read_bytes()))
    return data


def filing_rows(facts: list[IdentifiedFact]) -> list[FilingRow]:
    """The 10-Ks and 10-Qs behind a company's facts, with their fiscal labels.

    Rebuilt the way the facts fallback does (spec 7.4): the filing's most common (fy, fp),
    validated, then repaired for untagged 10-Qs.
    """
    by_accession: dict[str, list[IdentifiedFact]] = {}
    for stored in facts:
        by_accession.setdefault(stored.fact.accession_no, []).append(stored)
    rows = []
    for accession, group in by_accession.items():
        form = group[0].fact.form
        gaap = [s.fact.period_end for s in group if s.fact.taxonomy == "us-gaap"]
        if form not in ("10-K", "10-Q") or not gaap:
            continue
        end = max(gaap)
        label, _ = label_from_facts(
            form, end, [(s.fact.filing_fy, s.fact.filing_fp) for s in group]
        )
        filed = min(s.fact.filed_on for s in group)
        rows.append(
            FilingRow(
                accession,
                form,
                filed,
                end,
                label.fiscal_year if label else None,
                label.fiscal_period if label else None,
            )
        )
    labelled = [
        LabelledFiling(
            r.accession_no,
            r.form_type,
            r.period_of_report,
            FiscalLabel(r.fiscal_year, r.fiscal_period)
            if r.fiscal_year and r.fiscal_period
            else None,
        )
        for r in rows
    ]
    fixed = repair_quarter_labels(labelled)
    return [
        r._replace(
            fiscal_year=fixed[r.accession_no].fiscal_year,
            fiscal_period=fixed[r.accession_no].fiscal_period,
        )
        if r.accession_no in fixed
        else r
        for r in rows
    ]
