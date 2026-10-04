"""Shared test helpers: paths and the fixture loaders. Import from here, not from conftest."""

import hashlib
import json
import lzma
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from marketlens.ingestion.parsers.models import REQUIRED_ITEMS, ItemStatus
from marketlens.ingestion.parsers.text import squash, visible_text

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
        Anything else (`not_labelled`, an unrequired `present`, a `held` label) is not asserted.
        """
        label = self.documents[doc_id]["items"][code]
        match label["status"]:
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
# the Item number. Labels in the heading convention (see `uses_heading_anchors`) are checked
# against this at the offset of each anchor.
ITEM_HEADING = re.compile(r"Items?\s*(\d{1,2}[A-C]?)\b", re.IGNORECASE)

# A nonzero delta may skip at most this much text. A larger one is held for review, not written.
MAX_DELTA_SKIP = 200

# A body-convention start anchor may skip up to 3,000 characters of index-like text at the top of a
# body, and an end anchor sits before up to 1,500 characters of page furniture or a trailing table.
MAX_ANCHOR_SLACK = 5_000


def item_number(code: str) -> str:
    """The number printed in an Item heading for one of our codes: `I.2` is 2, `II.1A` is 1A."""
    return code.rpartition(".")[2]


def uses_heading_anchors(label: dict[str, Any]) -> bool:
    """Whether a label is in the heading convention (docs/specs/item-parser.md, section 4.3).

    The start anchor is this Item's heading and the end anchor is the next Item's heading; each
    boundary is the start of its anchor. A label marked `anchors: body` is still in the older body
    convention: the start anchor is the first words of the body and the end anchor the last words.
    Labels found by `section_title` use the body convention too.
    """
    return label.get("via") == "heading" and label.get("anchors") != "body"


@dataclass(frozen=True)
class Located:
    """One place a label fits in a document: the boundaries, and where its anchors sit."""

    start: int  # the section's start boundary: anchor position plus `start_delta`
    end: int  # the section's end boundary (exclusive): anchor position plus `end_delta`
    start_at: int  # index of the start anchor's first character
    end_at: int  # heading convention: index of the end anchor's first character; body: its end


def _occurrences(text: str, needle: str) -> Iterator[int]:
    at = text.find(needle)
    while at != -1:
        yield at
        at = text.find(needle, at + 1)


def locate_all(text: str, label: dict[str, Any]) -> list[Located]:
    """Every place in `text` where the label fits, best first.

    Heading convention: the boundaries are the starts of the two anchors (each plus its delta) and
    the distance between them is exactly the label's `chars`; a label should fit once. Body
    convention: the pair whose span best matches `chars`, as before; the end boundary is the end
    of the end anchor plus its delta. `text` is the document's `visible_text`.
    """
    start_delta, end_delta = label.get("start_delta", 0), label.get("end_delta", 0)
    found: list[Located] = []
    if uses_heading_anchors(label):
        for start_at in _occurrences(text, label["start"]):
            for end_at in _occurrences(text, label["end"]):
                start, end = start_at + start_delta, end_at + end_delta
                if end - start == label["chars"]:
                    found.append(Located(start, end, start_at, end_at))
        return found
    for start_at in _occurrences(text, label["start"]):
        for end_at in _occurrences(text, label["end"]):
            if end_at < start_at:
                continue
            span_end = end_at + len(label["end"])
            slack = label["chars"] - (span_end - start_at)
            if 0 <= slack <= MAX_ANCHOR_SLACK:
                found.append(
                    Located(start_at + start_delta, span_end + end_delta, start_at, span_end)
                )
    found.sort(key=lambda at: label["chars"] - (at.end - at.start))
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
