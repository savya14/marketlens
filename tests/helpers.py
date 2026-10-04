"""Shared test helpers: paths and the fixture loaders. Import from here, not from conftest."""

import hashlib
import json
import lzma
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from marketlens.ingestion.parsers.models import REQUIRED_ITEMS, ItemStatus
from marketlens.ingestion.parsers.text import visible_text

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.yml"
SEC_FIXTURES = ROOT / "tests" / "fixtures" / "sec"
FILINGS_FIXTURES = ROOT / "tests" / "fixtures" / "filings"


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
        Anything else (`not_labelled`, an unrequired `present`) is not asserted.
        """
        label = self.documents[doc_id]["items"][code]
        match label["status"]:
            case "present" if label.get("required", True):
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


# A start anchor may skip up to 3,000 characters of index-like text at the top of a body, and an
# end anchor sits before up to 1,500 characters of page furniture or a trailing table.
MAX_ANCHOR_SLACK = 5_000


def locate_label(text: str, label: dict[str, Any]) -> tuple[int, int] | None:
    """Where in `text` a labelled body sits: (start of the start anchor, end of the end anchor).

    The anchors may also occur elsewhere (in the contents, say), so the pair whose span best matches
    the label's `chars` is taken. `text` is the document's `visible_text`.
    """
    best: tuple[int, int] | None = None
    start_at = text.find(label["start"])
    while start_at != -1:
        end_at = text.find(label["end"], start_at)
        while end_at != -1:
            span_end = end_at + len(label["end"])
            slack = label["chars"] - (span_end - start_at)
            if 0 <= slack <= MAX_ANCHOR_SLACK and (
                best is None or slack < label["chars"] - (best[1] - best[0])
            ):
                best = (start_at, span_end)
            end_at = text.find(label["end"], end_at + 1)
        start_at = text.find(label["start"], start_at + 1)
    return best
