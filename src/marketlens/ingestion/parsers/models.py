"""What the Item parser returns. The rules behind every field are in docs/specs/item-parser.md."""

from dataclasses import dataclass
from typing import Literal

# The Item codes the parser returns for each form. 10-Q codes carry their Part: "I.2" is Part I
# Item 2 (MD&A), "II.1A" is Part II Item 1A (Risk Factors).
ITEM_CODES: dict[str, tuple[str, ...]] = {
    "10-K": ("1", "1A", "7", "7A", "8"),
    "10-Q": ("I.2", "II.1A"),
}

# The Items that parse status and coverage are about. A filing is covered when all are valid.
REQUIRED_ITEMS: dict[str, tuple[str, ...]] = {"10-K": ("1A", "7"), "10-Q": ("I.2",)}

# A section is valid when its confidence is at least this. Pointers and failed checks sit below it.
VALID_MIN_CONFIDENCE = 0.5

# `llm_assisted` is part of the schema (TRD section 3) but is not built in v0.1.
ParseMethod = Literal["heading", "section_title", "llm_assisted"]

# ok: every Item the form requires came back valid. partial: some section is valid, not all the
# required ones. unsupported: no section is valid, so the layout was not understood.
ParseStatus = Literal["ok", "partial", "unsupported"]


@dataclass(frozen=True)
class Section:
    """One Item of a filing.

    `text` is a slice of the visible text of the document, in the coordinate space of
    `marketlens.ingestion.parsers.text.visible_text`, so
    `text == visible_text(document)[char_start:char_end]` and
    `char_count == char_end - char_start`.
    """

    item_code: str  # 10-K: "1", "1A", "7", "7A", "8". 10-Q: "I.2", "II.1A"
    title: str  # heading text without "Item N.", for example "Risk Factors"
    text: str
    char_start: int
    char_end: int
    char_count: int
    parse_method: ParseMethod
    parse_confidence: float  # 0.0 to 1.0


@dataclass(frozen=True)
class ParseResult:
    sections: tuple[
        Section, ...
    ]  # at most one per item_code, ordered by char_start, not overlapping
    warnings: tuple[str, ...]  # each starts with an item code ("1A: ...") or "document: ..."
    status: ParseStatus
    parser_version: str
