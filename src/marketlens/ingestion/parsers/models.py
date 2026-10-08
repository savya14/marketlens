"""What the Item parser returns. The rules behind every field are in docs/specs/item-parser.md."""

from dataclasses import dataclass
from typing import Literal

# The Item codes the parser returns for each form. 10-Q codes carry their Part: "I.2" is Part I
# Item 2 (MD&A), "II.1A" is Part II Item 1A (Risk Factors).
ITEM_CODES: dict[str, tuple[str, ...]] = {
    "10-K": ("1", "1A", "7", "7A", "8"),
    "10-Q": ("I.2", "II.1A"),
}

# The Items that parse status and coverage are about. A filing is covered when all are found.
REQUIRED_ITEMS: dict[str, tuple[str, ...]] = {"10-K": ("1A", "7"), "10-Q": ("I.2",)}

# A found section has at least this confidence. A candidate that scores lower is not returned: its
# Item is `not_found` and a warning carries the score.
VALID_MIN_CONFIDENCE = 0.5

# `llm_assisted` is part of the schema (TRD section 3) but is not built in v0.1.
ParseMethod = Literal["heading", "section_title", "llm_assisted"]

# found: a valid section. pointer: the heading is there but its text points elsewhere in this
# document. by_reference: same, but the content is in an exhibit or the annual report. combined: the
# Item shares a heading with a lower Item. not_found: no heading and no title match, or a candidate
# that failed validation.
ItemStatus = Literal["found", "pointer", "by_reference", "combined", "not_found"]

# The reasons for a warning; section 2 of the spec says when each is used.
WarningCode = Literal[
    "not_found", "pointer", "by_reference", "combined", "too_short", "out_of_order", "unreadable"
]

# ok: every Item the form requires is found. partial: some Item is found, not all the required
# ones. unsupported: no Item is found, so the layout was not understood.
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
class ItemResult:
    """What the parser concluded about one Item code."""

    item_code: str
    status: ItemStatus
    section: Section | None = None  # set if and only if status == "found"
    combined_into: str | None = None  # set if and only if status == "combined": the lower Item

    def __post_init__(self) -> None:
        if (self.status == "found") != (self.section is not None):
            raise ValueError(f"Item {self.item_code}: a section goes with status 'found' only")
        if (self.status == "combined") != (self.combined_into is not None):
            raise ValueError(f"Item {self.item_code}: combined_into goes with 'combined' only")
        if self.section is not None:
            if self.section.item_code != self.item_code:
                raise ValueError(
                    f"Item {self.item_code}: the section is for Item {self.section.item_code}"
                )
            if self.section.parse_confidence < VALID_MIN_CONFIDENCE:
                raise ValueError(f"Item {self.item_code}: a found section needs confidence >= 0.5")


@dataclass(frozen=True)
class ParseWarning:
    """Something the parser decided that a reader of the result may want to look at.

    `item_code` is None for a warning about the whole document. The offsets are in the same text
    space as `Section` and say where the candidate sat; `confidence` is the candidate's score.
    Either may be None when the parser had no candidate.
    """

    code: WarningCode
    item_code: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    confidence: float | None = None

    def __post_init__(self) -> None:
        if (self.char_start is None) != (self.char_end is None):
            raise ValueError("a warning has both offsets or neither")
        if (
            self.char_start is not None
            and self.char_end is not None
            and not 0 <= self.char_start <= self.char_end
        ):
            raise ValueError(f"bad warning offsets {self.char_start}:{self.char_end}")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"warning confidence {self.confidence} is outside 0 to 1")


@dataclass(frozen=True)
class ParseResult:
    form_type: str  # "10-K" or "10-Q"
    items: tuple[ItemResult, ...]  # one per code in ITEM_CODES[form_type], in that order
    warnings: tuple[ParseWarning, ...]
    parser_version: str

    def __post_init__(self) -> None:
        if self.form_type not in ITEM_CODES:
            raise ValueError(f"form_type must be '10-K' or '10-Q', not {self.form_type!r}")
        if tuple(item.item_code for item in self.items) != ITEM_CODES[self.form_type]:
            raise ValueError(f"items must be one per {self.form_type} Item code, in order")

    @property
    def sections(self) -> tuple[Section, ...]:
        """The found sections in document order (not always Item order), not overlapping."""
        found = [item.section for item in self.items if item.section is not None]
        return tuple(sorted(found, key=lambda section: section.char_start))

    @property
    def status(self) -> ParseStatus:
        found = {item.item_code for item in self.items if item.status == "found"}
        if all(code in found for code in REQUIRED_ITEMS[self.form_type]):
            return "ok"
        return "partial" if found else "unsupported"
