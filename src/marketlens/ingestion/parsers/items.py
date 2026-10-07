"""The Item parser, stage 1: Items found by their "Item N" headings (docs/specs/item-parser.md).

`parse_items` reads one filing and returns one `ItemResult` per Item code. Claude implements this
module in two stages (Savya's decision, 2026-10-05; CLAUDE.md); the section-title fallback of spec
4.6 is stage 2. The steps, in the order `parse_items` runs them:

1. `visible_text_and_blocks`: the text space, and where its blocks start (spec 3).
2. `find_headings`: blocks that begin with "Item N", with their titles (4.1).
3. `assign_parts`: for a 10-Q, the Part each heading is in (4.4).
4. `drop_running_headers`, `merge_repeats`: page headers are not boundaries (4.2).
5. `spans`: each heading runs to the next heading (4.3).
6. `choose`: per Item, the longest span, which skips the contents page (4.2).
7. `classify`: a pointer or a by-reference Item, by its wording (4.5).
8. `is_too_short`, `out_of_order`: validation (4.7).

A pure function: no database, no network. It never raises on odd input (spec 2).
"""

import re
from bisect import bisect_right
from dataclasses import dataclass, replace
from typing import Literal

from marketlens.ingestion.parsers.models import (
    ITEM_CODES,
    ItemResult,
    ParseResult,
    ParseWarning,
    Section,
    WarningCode,
)
from marketlens.ingestion.parsers.text import squash, visible_text_and_blocks

PARSER_VERSION = "1"  # recorded in filings.parser_version; bump it when the output changes

HEADING_CONFIDENCE = 0.9  # a heading section that passed validation (spec 4.7)
FAILED_CONFIDENCE = 0.2  # the score a warning gives a candidate that failed validation

# An Item number: "1", "1A", "10". Not followed by ".digit", so an 8-K Item ("Item 2.02") in an
# exhibit list is not Item 2 (spec 4.1).
_NUMBER = r"\d{1,2}[A-C]?\b(?!\.\d)"

# The Unicode dashes, U+2010 to U+2015 (hyphen, en dash, em dash ...), built from their code points
# so the source holds no look-alike characters. Spec 4.1: normalise dashes.
_DASHES = "".join(chr(code) for code in range(0x2010, 0x2016))

# "Item 1A", "ITEM 7.", "Items 1 and 2.", "Item 1B, 2, 3, 4", "Item1A", then an optional
# separator (a full stop, a colon or a dash) before the title (spec 4.1).
_HEADING = re.compile(
    rf"Items?\s*(?P<numbers>{_NUMBER}(?:\s*(?:,|and|&|through)\s*{_NUMBER})*)"
    rf"\s*(?P<separator>[.:{_DASHES}-])?\s*",
    re.IGNORECASE,
)

# A heading's title is at most this long; a longer one is a sentence (the longest title in the
# fixtures is 86 characters).
MAX_TITLE_CHARS = 150

# A block that ends on one of these words is cut mid-phrase: the title goes on in the next block.
_DANGLING = re.compile(r"\b(?:and|of|the|for|to|in|on|&)\s*$", re.IGNORECASE)

# A contents line (spec 4.2) is shorter than this, and has dot leaders (an ellipsis character,
# U+2026, counts) or ends in a page reference ("57", "Pages 3-33").
CONTENTS_MAX_CHARS = 300
_ELLIPSIS = chr(0x2026)
_DOT_LEADERS = re.compile(rf"\s*(?:(?:\.\s?){{5,}}|{_ELLIPSIS}{{2,}})")
_PAGE_REFERENCE = re.compile(
    rf"\s+(?:pages?\s*)?\d{{1,3}}(?:\s*[-{_DASHES}]\s*\d{{1,3}})?\s*$", re.IGNORECASE
)

# Punctuation and dashes at the end of a title: "Risk Factors." reads "Risk Factors".
_TRAILING_PUNCTUATION = re.compile(rf"[\s.:;,{_DASHES}-]+$")

# "PART I", "Part II." at the start of a block: switches the Part of a 10-Q (spec 4.4).
_PART = re.compile(r"PART\s+(?P<part>II|I)\b", re.IGNORECASE)

# Form 10-Q's Items: (number, words of its title, squashed) and the Part it is in (spec 4.4). The
# same number names different Items in the two Parts: Item 2 is the MD&A in Part I and the
# unregistered sales of equity in Part II.
_FORM_10Q_TITLES: dict[tuple[str, str], str] = {
    ("1", "financialstatements"): "I",
    ("2", "discussionandanalysis"): "I",
    ("3", "quantitativeandqualitative"): "I",
    ("3", "qualitativeandquantitative"): "I",
    ("4", "controlsandprocedures"): "I",
    ("1", "legalproceedings"): "II",
    ("1A", "riskfactors"): "II",
    ("2", "unregisteredsales"): "II",
    ("3", "defaultsupon"): "II",
    ("4", "minesafety"): "II",
    ("5", "otherinformation"): "II",
    ("6", "exhibits"): "II",
}

# The shortest body each Item may have (spec 4.7). 7A and 8 are not in the spec's list; their
# floors keep a contents entry from passing as a section (the smallest labelled bodies are
# 1,625 and 115,404 characters).
MIN_CHARS: dict[str, int] = {
    "1": 2_000,
    "1A": 2_000,
    "7": 3_000,
    "7A": 500,
    "8": 2_000,
    "I.2": 3_000,
    "II.1A": 50,
}

# Pointers and by-reference Items are short and say where the content is (spec 4.5).
POINTER_MAX_CHARS = 2_500
_WORDING_WINDOW = 600  # characters from the start of the heading that are read for the wording
_BY_REFERENCE = re.compile(
    r"exhibit\s+13|annual report to (?:share|stock)holders|\b(?:19|20)\d\d annual report\b"
    r"|proxy statement",
    re.IGNORECASE,
)
_POINTER = re.compile(
    r"\b(?:see|refer to|can find|appears? on pages?|called for by this item"
    r"|required by this item|(?:is|are) (?:included|contained|presented|set forth|found) in)\b",
    re.IGNORECASE,
)

Kind = Literal["pointer", "by_reference"]


@dataclass(frozen=True)
class Heading:
    """An Item heading: a block that begins with "Item N" (spec 4.1)."""

    start: int  # offset of "Item" in the visible text
    numbers: tuple[str, ...]  # upper case; ("1A",), or ("7", "7A") for a combined heading
    title: str  # the heading's words after the number; "" for a title-less page header
    part: str | None = None  # "I" or "II" in a 10-Q (spec 4.4); None in a 10-K
    title_end: int = 0  # offset just after the title in the visible text; 0 when not known


@dataclass(frozen=True)
class Candidate:
    """A heading and the span it starts: up to the next heading (spec 4.3)."""

    heading: Heading
    end: int  # exclusive

    @property
    def length(self) -> int:
        return self.end - self.heading.start


def parse_items(document: bytes, form_type: str) -> ParseResult:
    """Split one filing (raw bytes, as downloaded) into the Items we index (spec 2)."""
    if form_type not in ITEM_CODES:
        raise ValueError(f"form_type must be '10-K' or '10-Q', not {form_type!r}")
    text, block_starts = visible_text_and_blocks(document)
    headings = find_headings(text, block_starts)
    if form_type == "10-Q":
        headings = assign_parts(text, block_starts, headings)
    headings = merge_repeats(drop_running_headers(headings))
    if not headings:
        return _unreadable(form_type)
    candidates = spans(headings, len(text))
    chosen = choose(form_type, [c for c in candidates if not is_contents_entry(text, c)])
    codes = ITEM_CODES[form_type]
    reasons = {code: precheck(form_type, code, chosen.get(code), text) for code in codes}
    passed = {code: chosen[code] for code, reason in reasons.items() if reason is None}
    for code in out_of_order(form_type, passed):
        reasons[code] = "out_of_order"
    items = tuple(
        item_result(form_type, code, chosen.get(code), reasons[code], text) for code in codes
    )
    warnings = tuple(
        found
        for code in codes
        if (found := item_warning(code, chosen.get(code), reasons[code])) is not None
    )
    return ParseResult(form_type, items, warnings, PARSER_VERSION)


# --------------------------------------------------------------------------------------
# Finding headings (spec 4.1, 4.2, 4.4)
# --------------------------------------------------------------------------------------


def find_headings(text: str, block_starts: tuple[int, ...]) -> list[Heading]:
    """Every block that begins with an Item number and reads as a heading (spec 4.1).

    A mention inside a sentence ("see Item 1A. Risk Factors") does not begin a block, so it is
    never a candidate. A block that begins with an Item number but is a sentence is not one
    either (`is_sentence`).
    """
    headings = []
    for start in block_starts:
        match = _HEADING.match(text, start)
        if match is None:
            continue
        separated = match.group("separator") is not None
        title = read_title(text, start, match.end(), block_starts, separated)
        if is_sentence(text, start, title, separated):
            continue
        numbers = tuple(n.upper() for n in re.findall(_NUMBER, match.group("numbers"), re.I))
        title_end = text.find(title, match.end()) + len(title) if title else match.end()
        headings.append(Heading(start, numbers, title, title_end=title_end))
    return headings


def read_title(
    text: str, start: int, after: int, block_starts: tuple[int, ...], separated: bool
) -> str:
    """The heading's title: the rest of its block, up to the first sentence end (spec 4.1).

    `after` is where the title would begin. When the number is alone in its block, the title is
    the next block if a separator follows the number ("Item 1A." and "Risk Factors" in two table
    cells); a bare "Item 1A" alone is a page header with no title (spec 4.2). So is a header
    followed by another Item number. A title-less header gives "". A title that ends on a word
    like "and" goes on in the next block (Lilly's Item 7 title is split in two).
    """
    own_end = block_end(block_starts, start, len(text))
    if after >= own_end and not separated:
        return ""
    end = block_end(block_starts, after, len(text))
    if _DANGLING.search(text[after:end]):
        end = block_end(block_starts, end, len(text))
    title = text[after:end]
    if _HEADING.match(title):
        return ""
    return _TRAILING_PUNCTUATION.sub("", title.split(". ", 1)[0].strip())


def block_end(block_starts: tuple[int, ...], position: int, text_length: int) -> int:
    """Where the block holding `position` ends: the next block start after it, or the text end."""
    following = bisect_right(block_starts, position)
    return block_starts[following] if following < len(block_starts) else text_length


def is_sentence(text: str, start: int, title: str, separated: bool) -> bool:
    """Whether a block that begins with an Item number is a sentence, not a heading (spec 4.1).

    Four signs, each seen in the fixtures: the block continues a sentence from the block before
    ("detailed in Part I, | Item 1A: Risk Factors in ..."); a comma follows the number ("Item 8,
    Note 2"); the title is lower case with no separator ("Item 7 of this report"); or the title
    runs on like prose ("Items 1 and 2—Business and Properties, contain forward-looking ...").
    The longest real title in the fixtures is 86 characters. A note in brackets after the title
    ("(dollars in millions, except per share amounts)", Newmont and Costco) is not counted.
    """
    if char_before(text, start) == ",":
        return True
    if title.startswith((",", ";")):
        return True
    if title[:1].islower() and not separated:
        return True
    return (
        len(title.split(" (", 1)[0]) > MAX_TITLE_CHARS
    )  # "(dollars in millions ...)" is not prose


def char_before(text: str, position: int) -> str:
    """The last character before `position` that is not a space ("" at the start)."""
    index = position - 1
    while index >= 0 and text[index] == " ":
        index -= 1
    return text[index] if index >= 0 else ""


def assign_parts(
    text: str, block_starts: tuple[int, ...], headings: list[Heading]
) -> list[Heading]:
    """Give each 10-Q heading the Part it is in (spec 4.4).

    A PART I or PART II heading sets the Part for the Items after it, until their numbers start
    again. Without such a usable PART heading, the Item's title decides (`part_from_title`), and
    when the title is not one of Form 10-Q's, a restart of the numbers begins the other Part.
    That covers a contents page that ends in Part II followed by a body with no PART I heading:
    the body's "Item 1. Financial Statements" is Part I by its title.
    """
    markers = [
        (start, match.group("part").upper())
        for start in block_starts
        if (match := _PART.match(text, start)) is not None
    ]
    positions = [start for start, _ in markers]
    current, usable = "I", False
    previous: Heading | None = None
    assigned = []
    for heading in headings:
        index = bisect_right(positions, heading.start) - 1
        if index >= 0 and (previous is None or positions[index] > previous.start):
            current, usable = markers[index][1], True
        elif previous is not None and restarts(previous, heading):
            current, usable = ("II" if current == "I" else "I"), False
        if not usable:
            current = part_from_title(heading) or current
        assigned.append(replace(heading, part=current))
        previous = heading
    return assigned


def restarts(previous: Heading, heading: Heading) -> bool:
    """Whether the Item numbers start again: this heading's Item comes before the previous one's."""
    return item_rank(heading.numbers[0]) < item_rank(previous.numbers[0])


def item_rank(number: str) -> tuple[int, str]:
    """The order of an Item number: 1 < 1A < 1B < 2 < 10."""
    digits = number.rstrip("ABC")
    return int(digits), number[len(digits) :]


def part_from_title(heading: Heading) -> str | None:
    """The Part a 10-Q Item belongs to by its title, from Form 10-Q's fixed titles (spec 4.4)."""
    title = squash(heading.title)
    for (number, words), part in _FORM_10Q_TITLES.items():
        if heading.numbers[0] == number and words in title:
            return part
    return None


def drop_running_headers(headings: list[Heading]) -> list[Heading]:
    """Drop title-less headers ("Item 1A", "Item 1B, 2, 3, 4"): page furniture (spec 4.2).

    They never start or end a section, so a header in front of a heading stays in the section
    before it.
    """
    return [heading for heading in headings if heading.title]


def merge_repeats(headings: list[Heading]) -> list[Heading]:
    """Keep the first of consecutive repeats of a heading: a repeated page header (spec 4.2)."""
    kept: list[Heading] = []
    for heading in headings:
        if kept and repeats(kept[-1], heading):
            continue
        kept.append(heading)
    return kept


def repeats(earlier: Heading, later: Heading) -> bool:
    """Whether `later` is `earlier` printed again as a page header (spec 4.2).

    The same Item numbers and Part, and a title that begins with the earlier title, case and
    punctuation ignored: Mastercard's header adds words ("... DATA - NOTES TO CONSOLIDATED ...").
    A different title is not a repeat: Conoco's sentence "Items 1 and 2—Business and Properties,
    contain ..." comes before its heading "Items 1 and 2. BUSINESS AND PROPERTIES".
    """
    same_item = (earlier.numbers, earlier.part) == (later.numbers, later.part)
    return same_item and squash(later.title).startswith(squash(earlier.title))


# --------------------------------------------------------------------------------------
# Cutting and choosing (spec 4.3, 4.2, 4.1)
# --------------------------------------------------------------------------------------


def spans(headings: list[Heading], text_length: int) -> list[Candidate]:
    """Each heading runs to the start of the next heading of any Item, or to the end (4.3)."""
    ends = [heading.start for heading in headings[1:]] + [text_length]
    return [Candidate(heading, end) for heading, end in zip(headings, ends, strict=True)]


def item_codes(form_type: str, heading: Heading) -> tuple[str, ...]:
    """The codes we keep (spec 1) that a heading names: "1A", or "I.2" in Part I of a 10-Q."""
    named = (
        heading.numbers
        if form_type == "10-K"
        else tuple(f"{heading.part}.{number}" for number in heading.numbers)
    )
    return tuple(code for code in named if code in ITEM_CODES[form_type])


def owner(form_type: str, candidate: Candidate) -> str:
    """The Item that gets the body of a heading: the lowest it names (spec 4.1, combined)."""
    return min(item_codes(form_type, candidate.heading), key=ITEM_CODES[form_type].index)


def is_contents_entry(text: str, candidate: Candidate) -> bool:
    """Whether a candidate is a line of a contents page, not a section (spec 4.2).

    A contents line is short and, after its title, has only dot leaders or a page reference ("57",
    "Pages 3-33"); in a one-block line the page number ends the title itself. A real short Item
    has words after its title ("There have been no material changes ... Form 10-K. 58"), and a
    page number after a full stop is a page footer, not a contents reference.
    """
    if candidate.length >= CONTENTS_MAX_CHARS:
        return False
    rest = text[max(candidate.heading.title_end, candidate.heading.start) : candidate.end]
    if _DOT_LEADERS.match(rest) or _PAGE_REFERENCE.fullmatch(rest):
        return True
    return not rest.strip() and _PAGE_REFERENCE.search(candidate.heading.title) is not None


def choose(form_type: str, candidates: list[Candidate]) -> dict[str, Candidate]:
    """Per Item code, the longest candidate (spec 4.2, TRD step 3).

    `candidates` exclude contents entries (`is_contents_entry`). The body runs for pages, so the
    longest is the body; the length also settles a candidate the contents check misses.
    """
    chosen: dict[str, Candidate] = {}
    for candidate in candidates:
        for code in item_codes(form_type, candidate.heading):
            if code not in chosen or candidate.length > chosen[code].length:
                chosen[code] = candidate
    return chosen


# --------------------------------------------------------------------------------------
# Pointers and validation (spec 4.5, 4.7)
# --------------------------------------------------------------------------------------


def classify(form_type: str, code: str, span_text: str) -> Kind | None:
    """`pointer` or `by_reference` when a short Item says its content is elsewhere (spec 4.5).

    By reference: it names another document (Exhibit 13, the annual report to shareholders). A
    pointer: it sends the reader elsewhere in this one ("see", "refer to", "is included in").
    10-Q Part II Item 1A is never one: "Refer to the risk factors in our Form 10-K" is a real
    Item 1A (spec 4.7).
    """
    if code == "II.1A" or len(span_text) >= POINTER_MAX_CHARS:
        return None
    window = span_text[:_WORDING_WINDOW]
    if _BY_REFERENCE.search(window):
        return "by_reference"
    if _POINTER.search(window):
        return "pointer"
    return None


def is_too_short(code: str, length: int) -> bool:
    """Whether a body is under its Item's floor (spec 4.7, MIN_CHARS)."""
    return length < MIN_CHARS[code]


def out_of_order(form_type: str, passed: dict[str, Candidate]) -> set[str]:
    """Items whose section starts before the section of an earlier Item (spec 4.7).

    Walking the codes in Item order, each section must start after the last one kept.
    """
    late: set[str] = set()
    last_start = -1
    for code in ITEM_CODES[form_type]:
        if code not in passed:
            continue
        if passed[code].heading.start < last_start:
            late.add(code)
        else:
            last_start = passed[code].heading.start
    return late


def precheck(
    form_type: str, code: str, candidate: Candidate | None, text: str
) -> WarningCode | None:
    """Why this Item's candidate is not a section, before the order check; None if it passes."""
    if candidate is None:
        return "not_found"
    if owner(form_type, candidate) != code:
        return "combined"
    kind = classify(form_type, code, text[candidate.heading.start : candidate.end])
    if kind is not None:
        return kind
    if is_too_short(code, candidate.length):
        return "too_short"
    return None


# --------------------------------------------------------------------------------------
# The result (spec 2)
# --------------------------------------------------------------------------------------


def item_result(
    form_type: str, code: str, candidate: Candidate | None, reason: WarningCode | None, text: str
) -> ItemResult:
    """The ItemResult for one code: found with its section, or the status the reason names."""
    if reason is None and candidate is not None:
        return ItemResult(code, "found", section(code, candidate, text))
    if reason == "combined" and candidate is not None:
        return ItemResult(code, "combined", combined_into=owner(form_type, candidate))
    if reason == "pointer" or reason == "by_reference":
        return ItemResult(code, reason)
    return ItemResult(code, "not_found")


def section(code: str, candidate: Candidate, text: str) -> Section:
    """A found section: the slice of the visible text from its heading to the next (spec 3)."""
    start, end = candidate.heading.start, candidate.end
    return Section(
        item_code=code,
        title=candidate.heading.title,
        text=text[start:end],
        char_start=start,
        char_end=end,
        char_count=end - start,
        parse_method="heading",
        parse_confidence=HEADING_CONFIDENCE,
    )


def item_warning(
    code: str, candidate: Candidate | None, reason: WarningCode | None
) -> ParseWarning | None:
    """The warning that says why an Item is not found (spec 2); None for a found Item.

    It carries the candidate's offsets when there was one, and a failed validation's score.
    """
    if reason is None:
        return None
    if candidate is None:
        return ParseWarning(reason, code)
    failed = reason in ("too_short", "out_of_order")
    return ParseWarning(
        reason,
        code,
        candidate.heading.start,
        candidate.end,
        FAILED_CONFIDENCE if failed else None,
    )


def _unreadable(form_type: str) -> ParseResult:
    """No Item heading at all: every Item not_found and one warning for the document (spec 2)."""
    items = tuple(ItemResult(code, "not_found") for code in ITEM_CODES[form_type])
    return ParseResult(form_type, items, (ParseWarning("unreadable"),), PARSER_VERSION)
