"""The Item parser: Items found by "Item N" headings, else by title (docs/specs/item-parser.md).

`parse_items` reads one filing and returns one `ItemResult` per Item code. Claude implements this
module in two stages (Savya's decision, 2026-10-05; CLAUDE.md): Item headings (stage 1) and the
section-title fallback of spec 4.6 (stage 2). The steps, in the order `parse_items` runs them:

1. `visible_layout`: the text space, its blocks, their looks and the pages (spec 3, 4.6).
2. `find_headings`: blocks that begin with "Item N", with their titles (4.1).
3. `assign_parts`: for a 10-Q, the Part each heading is in (4.4).
4. `drop_running_headers`, `merge_repeats`: page headers are not boundaries (4.2).
5. `spans`: each heading runs to the next heading (4.3).
6. `choose`: per Item, the longest span, which skips the contents page (4.2).
7. `classify`: a pointer or a by-reference Item, by its wording (4.5).
8. `is_too_short`, `out_of_order`: validation (4.7).
9. `find_by_title`: 10-K 1A and 7 and 10-Q I.2 that no heading gave, found by their own title
   (`title_start`) and ended by the filer's index (`end_by_index`) or the first top-level end
   heading (`end_by_vocabulary`, `top_level`) (4.6).

A pure function: no database, no network. It never raises on odd input (spec 2).
"""

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, replace
from functools import cached_property
from itertools import pairwise
from typing import Literal, NamedTuple

from marketlens.ingestion.parsers.models import (
    ITEM_CODES,
    ItemResult,
    ParseResult,
    ParseWarning,
    Section,
    WarningCode,
)
from marketlens.ingestion.parsers.text import Layout, Look, squash, visible_layout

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

# --- the section-title fallback (spec 4.6) -------------------------------------------------

TITLE_CONFIDENCE = 0.7  # a section_title section that passed validation (spec 4.7)

# The Items found by their own title when no heading finds them, and that title (spec 4.6): case
# ignored, "(MD&A)" and trailing punctuation allowed.
_RIGHT_QUOTE = chr(0x2019)  # the typographic apostrophe, by code point (no look-alike in source)
_APOSTROPHE = f"['{_RIGHT_QUOTE}]"
_TITLE_TAIL = r"(?:\s*\(MD&A\))?\s*[.:]?"
_MDA_TITLE = (  # the long form may stop after any of its word groups, or say "Operation"
    rf"management{_APOSTROPHE}s\s+discussion\s+and\s+analysis"
    r"(?:\s+of\s+financial\s+condition(?:\s+and\s+results(?:\s+of\s+operations?)?)?)?"
)
_TITLES: dict[tuple[str, str], re.Pattern[str]] = {
    ("10-K", "1A"): re.compile(rf"risk\s+factors{_TITLE_TAIL}", re.IGNORECASE),
    ("10-K", "7"): re.compile(_MDA_TITLE + _TITLE_TAIL, re.IGNORECASE),
    ("10-Q", "I.2"): re.compile(_MDA_TITLE + _TITLE_TAIL, re.IGNORECASE),
}

# Up to two capitalised words may come before the title in an all-capitals heading (Southern
# Company's "COMBINED MANAGEMENT'S DISCUSSION AND ANALYSIS").
_LEAD_WORD = re.compile(rf"[A-Z&{_RIGHT_QUOTE}']+ ")
MAX_LEAD_WORDS = 2

# A contents cell: a page or Part reference alone in its block ("29", "II-2", "1A", "I", "Pages
# 3-33"). A title with one after it, or with two among the next six blocks, is on a contents page.
_PAGE_CELL = re.compile(
    rf"(?:Part\s+)?[IVX]{{1,4}}|(?:[IVX]+-)?\d{{1,3}}|\d{{1,2}}[A-C]"
    rf"|pages?\s+\d{{1,3}}(?:\s*[-{_DASHES}]\s*\d{{1,3}})?",
    re.IGNORECASE,
)
MIN_ACRONYM_CHARS = 2  # "RF" for Risk Factors; one letter is not an acronym
CONTENTS_LOOKAHEAD_BLOCKS = 6
CONTENTS_GROUP_CELLS = 2

# A page's footer is its last 40 characters: its printed number is there, and a title there is
# furniture ("Risk Factors 39").
FOOTER_CHARS = 40
# A block that recurs at the bottom of many pages, identical apart from its digits, is furniture
# whatever its length (Savya, 2026-10-08); the 40-character zone stays as the fallback.
FURNITURE_BLOCKS = 3  # how many of a page's last blocks can be furniture
FURNITURE_MIN_PAGES = 5  # on how many pages a block must recur
_DIGITS = re.compile(r"\d+")
_PAGE_NUMBER = re.compile(r"(?<![\w.,$-])(\d{1,3})(?![\w.,%-])")

# What can end a section found by its title (spec 4.6): an Item heading, or a block that begins
# with an SEC Item title, a financial-statement heading or Forward-Looking Statements.
_END_VOCABULARY = re.compile(
    "|".join(
        (
            r"risk factors",
            r"unresolved staff comments",
            r"cybersecurity",
            r"legal proceedings",
            r"mine safety disclosures",
            r"market for (?:the )?registrant",
            r"selected financial data",
            rf"management{_APOSTROPHE}s discussion and analysis",
            r"quantitative and qualitative disclosures",
            r"qualitative and quantitative disclosures",
            r"financial statements and supplementary data",
            r"changes in and disagreements",
            r"controls and procedures",
            r"directors, executive officers",
            r"executive compensation",
            r"security ownership",
            r"certain relationships",
            r"principal account\w+ fees",
            r"exhibits(?:,| and) financial statement schedules",
            r"report of independent registered public accounting firm",
            rf"management{_APOSTROPHE}s report on internal control",
            rf"management{_APOSTROPHE}s responsibility for",
            r"(?:\S+ (?:& \S+ )?)?(?:consolidated )?statements? of (?:consolidated )?"
            r"(?:income|earnings|operations)",
            r"forward-looking statements",
        )
    ),
    re.IGNORECASE,
)
HEADING_BLOCK_CHARS = 120  # a block this short, or in capitals, or cut at ". ", reads as a heading

# Form 10-K's and 10-Q's Item titles, matched against a whole block: such a block is a top-level
# heading like an "Item N" one, unless it is nested (Savya's decision 3, 2026-10-07).
_SEC_TITLES: dict[str, re.Pattern[str]] = {
    form: re.compile(rf"(?:{'|'.join(titles)})[.:]?", re.IGNORECASE)
    for form, titles in (
        (
            "10-K",
            (
                r"business",
                r"risk factors",
                r"unresolved staff comments",
                r"cybersecurity",
                r"properties",
                r"legal proceedings",
                r"mine safety disclosures",
                rf"market for (?:the )?registrant{_APOSTROPHE}?s common equity,? related"
                r" stockholder matters and issuer purchases of equity securities",
                r"\[?reserved\]?",
                r"selected financial data",
                rf"management{_APOSTROPHE}s discussion and analysis of financial condition and"
                r" results of operations",
                r"quantitative and qualitative disclosures? about market risk",
                r"financial statements and supplementary data",
                r"changes in and disagreements with accountants on accounting and financial"
                r" disclosure",
                r"controls and procedures",
                r"other information",
                r"disclosure regarding foreign jurisdictions that prevent inspections",
                r"directors, executive officers and corporate governance",
                r"executive compensation",
                r"security ownership of certain beneficial owners and management and related"
                r" stockholder matters",
                r"certain relationships and related transactions, and director independence",
                r"principal accountant fees and services",
                r"exhibits(?:,| and) financial statement schedules",
                r"form 10-k summary",
            ),
        ),
        (
            "10-Q",
            (
                r"financial statements",
                rf"management{_APOSTROPHE}s discussion and analysis of financial condition and"
                r" results of operations",
                r"quantitative and qualitative disclosures? about market risk",
                r"controls and procedures",
                r"legal proceedings",
                r"risk factors",
                r"unregistered sales of equity securities and use of proceeds",
                r"defaults upon senior securities",
                r"mine safety disclosures",
                r"other information",
                r"exhibits",
            ),
        ),
    )
}

# A section is nested under its own title when that title repeats as a page header within this
# many characters after a candidate end, on a later page (Savya's decision 2, 2026-10-07).
NESTING_WINDOW = 20_000
OWN_TITLE_KEY = 25  # squashed characters of the section's title that identify its page headers

# The filer's contents page can list subsections under the section's own row (Intel's MD&A over
# "Non-GAAP Financial Measures"): a heading it lists there is nested, not an end (spec 4.6).
SUBSECTION_ROWS_MAX = 80  # blocks read after the section's contents row
SUBSECTION_KEY_CHARS = 60  # squashed characters of a listed title that identify its heading
SUBSECTION_MIN_KEY = 6  # a shorter key would match too much

# The filer's cross-reference index (GE, Intel, McDonald's): Item numbers and their pages.
_INDEX_TITLE = re.compile(r"cross[- ]?reference index", re.IGNORECASE)
INDEX_REGION_CHARS = 6_000
_INDEX_ITEM = re.compile(r"Item\s*(\d{1,2}[A-C]?)\b\.?")
_INDEX_PART_II = re.compile(r"Part II")
_INDEX_NOTE_LETTER = re.compile(r"\(\w\)")
_PAGE_RANGE = re.compile(rf"(?<![\w-])(\d{{1,3}})(?:\s*[-{_DASHES}]\s*(\d{{1,3}}))?(?![\w-])")
MAX_INDEX_GAP_PAGES = 1  # Intel's MD&A topics are merged across its one nested 7A page
_FIRST_NINE_ITEMS = re.compile(r"(?:I+\.)?[1-9][A-C]?")
_CONTENTS_HEADER = "Table of Contents"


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


@dataclass(frozen=True)
class Pages:
    """The filing's pages: where each starts, and the number printed on those that show one."""

    starts: tuple[int, ...]  # 0, then the first block of each later page
    numbers: dict[int, int]  # page index -> printed page number

    def index_at(self, offset: int) -> int:
        """The page (counted from 0) that holds `offset`."""
        return bisect_right(self.starts, offset) - 1

    def number_at(self, offset: int) -> int | None:
        """The printed number of the last numbered page that starts at or before `offset`."""
        before = [i for i in self.numbers if self.starts[i] <= offset]
        return self.numbers[max(before)] if before else None

    def start_of(self, number: int) -> int | None:
        """Where the first page printed `number` starts; None if no page shows it."""
        found = [self.starts[i] for i, n in self.numbers.items() if n == number]
        return min(found) if found else None


def parse_items(document: bytes, form_type: str) -> ParseResult:
    """Split one filing (raw bytes, as downloaded) into the Items we index (spec 2)."""
    if form_type not in ITEM_CODES:
        raise ValueError(f"form_type must be '10-K' or '10-Q', not {form_type!r}")
    layout = visible_layout(document)
    text, block_starts = layout.text, layout.block_starts
    found_headings = find_headings(text, block_starts)
    headings = found_headings
    if form_type == "10-Q":
        headings = assign_parts(text, block_starts, headings)
    headings = merge_repeats(drop_running_headers(headings))
    candidates = spans(headings, len(text))
    chosen = choose(form_type, [c for c in candidates if not is_contents_entry(text, c)])
    codes = ITEM_CODES[form_type]
    reasons = validate(form_type, chosen, text)
    by_title = find_by_title(form_type, layout, found_headings, reasons)
    if not headings and not by_title:
        return _unreadable(form_type)
    if by_title:
        chosen = cut_at_titles(chosen, by_title)
        reasons = validate(form_type, chosen, text)
    for code, candidate in by_title.items():
        chosen[code], reasons[code] = candidate, None
    items = tuple(
        item_result(form_type, code, chosen.get(code), reasons[code], text, code in by_title)
        for code in codes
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
    return [Candidate(heading, end) for heading, end in zip(headings, ends, strict=False)]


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


def validate(
    form_type: str, chosen: dict[str, Candidate], text: str
) -> dict[str, WarningCode | None]:
    """Why each Item's candidate is not a section, None where it passes (spec 4.5, 4.7)."""
    reasons = {
        code: precheck(form_type, code, chosen.get(code), text) for code in ITEM_CODES[form_type]
    }
    passed = {code: chosen[code] for code, reason in reasons.items() if reason is None}
    for code in out_of_order(form_type, passed):
        reasons[code] = "out_of_order"
    return reasons


def cut_at_titles(
    chosen: dict[str, Candidate], by_title: dict[str, Candidate]
) -> dict[str, Candidate]:
    """End each heading section at a section found by its title that starts inside it (4.3, 4.6).

    A section runs to the next major section heading, and a title heading is one: Southern
    Company's Item 7A heading is followed by the whole combined MD&A, which is Item 7's, so Item 7A
    is only its own short pointer.
    """
    title_starts = sorted(candidate.heading.start for candidate in by_title.values())
    cut = {}
    for code, candidate in chosen.items():
        inside = [s for s in title_starts if candidate.heading.start < s < candidate.end]
        cut[code] = replace(candidate, end=inside[0]) if inside else candidate
    return cut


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
# The section-title fallback (spec 4.6)
# --------------------------------------------------------------------------------------


def find_by_title(
    form_type: str,
    layout: Layout,
    headings: list[Heading],
    reasons: dict[str, WarningCode | None],
) -> dict[str, Candidate]:
    """Required Items no heading found, found by their own title instead (spec 4.6).

    Only for 10-K 1A and 7 and 10-Q I.2, and only when the heading gave no section or a pointer;
    a by-reference or combined Item stays as it is. A title section must pass its Item's floor
    (4.7); it is not in the order check, because filers print these sections out of Item order
    (Eaton's and Deere's MD&A come after Item 8 or Item 16).
    """
    found: dict[str, Candidate] = {}
    pages: Pages | None = None
    for (form, code), pattern in _TITLES.items():
        if form != form_type or reasons.get(code) in (None, "by_reference", "combined"):
            continue
        start = title_start(layout, pattern, headings)
        if start is None:
            continue
        pages = pages or read_pages(layout)
        end = title_end(form_type, code, layout, pages, headings, start)
        candidate = Candidate(Heading(start.offset, (), start.title), end)
        if not is_too_short(code, candidate.length):
            found[code] = candidate
    return found


@dataclass(frozen=True)
class TitleStart:
    """Where a section found by its title starts, and the title as printed (spec 4.6)."""

    offset: int
    title: str


# --- the start -----------------------------------------------------------------------------


def title_start(
    layout: Layout, pattern: re.Pattern[str], headings: list[Heading]
) -> TitleStart | None:
    """The first title heading in the body (spec 4.6): the section starts there.

    Contents rows and contents group headings, page footers and the title part of an "Item N"
    heading (Deere's "ITEM 7." | "MANAGEMENT'S DISCUSSION ..." | "See the information ...") are
    not title headings. The first one left is the body's: a later one is the section's own page
    header (Chevron, JPMorgan, Morgan Stanley repeat the title on every page).
    """
    text, starts = layout.text, layout.block_starts
    pages = Pages((0, *layout.page_starts), {})
    furniture = repeated_footers(layout)
    for block in starts:
        found = match_title(layout, block, pattern)
        if found is None or in_item_heading(block, headings):
            continue
        if is_contents_title(layout, block, found.block_end):
            continue
        title = _TRAILING_PUNCTUATION.sub("", text[block : found.title_end].strip())
        if is_glossary_row(layout, block, title):
            continue
        if block in furniture or in_footer(pages, block, len(text)):
            continue
        return TitleStart(block, title)
    return None


class TitleMatch(NamedTuple):
    """A title heading found at a block: where its words end, and where its last block ends."""

    title_end: int
    block_end: int


def match_title(layout: Layout, block: int, pattern: re.Pattern[str]) -> TitleMatch | None:
    """The title heading at `block`, or None if the block does not hold one.

    The block holds the title and nothing else, or the title and a full stop before the text runs
    on ("FORWARD-LOOKING STATEMENTS. Our ..."). The title may run over blocks of the same look
    (Morgan Stanley's "Management's " | "Discussion and Analysis ..."), and in an all-capitals
    block up to two words may come before it (`_LEAD_WORD`). The title is the heading's words
    only: for a run-in heading ("... (MD&A). The consolidated ...") it ends before the text that
    runs on in the block, which `block_end` includes.
    """
    text, starts = layout.text, layout.block_starts
    end = block_end(starts, block, len(text))
    for at in lead_positions(text[block:end], block):
        match = pattern.match(text, at)
        if match is None:
            continue
        last = starts[bisect_right(starts, match.end() - 1) - 1]
        if any(
            layout.looks.get(b) != layout.looks.get(block)
            for b in starts_between(starts, block, last)
        ):
            continue
        last_end = block_end(starts, last, len(text))
        rest = text[match.end() : last_end]
        if not rest.strip() or text[match.end() - 1] == "." or rest.startswith(". "):
            return TitleMatch(match.end(), last_end)
    return None


def lead_positions(block_text: str, block: int) -> list[int]:
    """Where a title may begin in a block: its start, then after each of up to two lead words.

    A lead word must have the title after it in the same block: Intel's glossary row "MD&A" |
    "Management's Discussion and Analysis" is two blocks, and the first is not a lead word.
    """
    positions = [block]
    if not block_text.isupper():
        return positions
    at = 0
    for _ in range(MAX_LEAD_WORDS):
        lead = _LEAD_WORD.match(block_text, at)
        if lead is None or not block_text[lead.end() :].strip():
            break
        at = lead.end()
        positions.append(block + at)
    return positions


def starts_between(block_starts: tuple[int, ...], first: int, last: int) -> tuple[int, ...]:
    """The block starts after `first`, up to and including `last`."""
    return block_starts[bisect_right(block_starts, first) : bisect_right(block_starts, last)]


def in_item_heading(block: int, headings: list[Heading]) -> bool:
    """Whether `block` is an "Item N" heading or a block of its title (spec 4.1)."""
    index = bisect_right([h.start for h in headings], block) - 1
    if index < 0:
        return False
    heading = headings[index]
    return block < max(heading.title_end, heading.start + 1)


def is_contents_title(layout: Layout, block: int, title_block_end: int) -> bool:
    """Whether a title heading is on a contents page (spec 4.2), not in the body.

    A contents row: the title then a page or Part cell ("Risk Factors" | "79"); a page number in
    the title's own block already keeps it from being a title heading (`match_title`). A contents
    group: page cells in the next blocks (Chevron's Financial Table of Contents puts its MD&A
    title over a list of topics and pages).
    """
    text, starts = layout.text, layout.block_starts
    following = starts[bisect_right(starts, title_block_end - 1) :][:CONTENTS_LOOKAHEAD_BLOCKS]
    cells = [is_page_cell(text, starts, b) for b in following]
    return bool(cells) and (cells[0] or sum(cells) >= CONTENTS_GROUP_CELLS)


def is_glossary_row(layout: Layout, block: int, title: str) -> bool:
    """Whether a title is the definition cell of an abbreviation table row (spec 4.6).

    Intel's glossary lists "MD&A" | "Management's Discussion and Analysis" among a hundred other
    terms: the block before the title is the title's acronym, which no heading has.
    """
    before = bisect_left(layout.block_starts, block) - 1
    if before < 0:
        return False
    previous = layout.text[layout.block_starts[before] : block].strip()
    return len(previous) >= MIN_ACRONYM_CHARS and acronym(title).startswith(previous)


def acronym(title: str) -> str:
    """The initials of a title's words, "and" as "&" and "of" and "the" left out ("MD&A")."""
    words = re.findall(rf"[A-Za-z]+(?:{_APOSTROPHE}s)?|&", title)
    return "".join(
        "&" if word.lower() == "and" else word[0].upper()
        for word in words
        if word.lower() not in ("of", "the")
    )


def is_page_cell(text: str, block_starts: tuple[int, ...], block: int) -> bool:
    """Whether a block holds only a page or Part reference (`_PAGE_CELL`)."""
    end = block_end(block_starts, block, len(text))
    return _PAGE_CELL.fullmatch(text[block:end].strip()) is not None


def in_footer(pages: Pages, offset: int, text_length: int) -> bool:
    """Whether `offset` is in its page's last `FOOTER_CHARS` characters (spec 4.6)."""
    index = pages.index_at(offset)
    page_end = pages.starts[index + 1] if index + 1 < len(pages.starts) else text_length
    return offset >= page_end - FOOTER_CHARS


def repeated_footers(layout: Layout) -> frozenset[int]:
    """The blocks at the bottom of pages that recur there, whatever their length (spec 4.6).

    A page's last `FURNITURE_BLOCKS` blocks are compared across pages with their digits blanked
    ("MD&A | Management's Discussion and Analysis | 22" is three footer blocks, the page number
    changing); one that recurs on `FURNITURE_MIN_PAGES` pages is page furniture, not a heading.
    Only the bottom is read: a page header that repeats the section's title is, at its first
    page, the title heading itself.
    """
    text, starts = layout.text, layout.block_starts
    bounds = (0, *layout.page_starts, len(text))
    pages_of: dict[str, set[int]] = {}
    blocks_of: dict[str, list[int]] = {}
    for page, (first, last) in enumerate(pairwise(bounds)):
        for block in starts[bisect_left(starts, first) : bisect_left(starts, last)][
            -FURNITURE_BLOCKS:
        ]:
            key = _DIGITS.sub("#", squash(text[block : block_end(starts, block, len(text))]))
            pages_of.setdefault(key, set()).add(page)
            blocks_of.setdefault(key, []).append(block)
    return frozenset(
        block
        for key, pages in pages_of.items()
        if len(pages) >= FURNITURE_MIN_PAGES
        for block in blocks_of[key]
    )


# --- pages ---------------------------------------------------------------------------------


def read_pages(layout: Layout) -> Pages:
    """The pages and their printed numbers (spec 4.6, for the cross-reference index).

    A page's number is a 1-3 digit number in its footer (its last 40 characters: "2022 FORM
    10-K 3", "8 2024 FORM 10-K"), kept only when the page before or after shows the number that
    continues the sequence (+1, or +2 over an unnumbered page), so a contents page that ends in
    "Signatures 91" is not page 91.
    """
    starts = (0, *layout.page_starts)
    ends = (*layout.page_starts, len(layout.text))
    footers = [
        footer_numbers(layout.text, max(a, b - FOOTER_CHARS), b)
        for a, b in zip(starts, ends, strict=True)
    ]
    numbers = {}
    for index, candidates in enumerate(footers):
        kept = [n for n in candidates if continues_sequence(footers, index, n)]
        if len(kept) == 1:
            numbers[index] = kept[0]
    return Pages(starts, numbers)


def footer_numbers(text: str, start: int, end: int) -> set[int]:
    """The 1-3 digit numbers standing alone in text[start:end]."""
    return {int(match.group(1)) for match in _PAGE_NUMBER.finditer(text[start:end])}


def continues_sequence(footers: list[set[int]], index: int, number: int) -> bool:
    """Whether a page within two of `index` shows the number that continues `number`."""
    return any(
        0 <= other < len(footers) and number + other - index in footers[other]
        for other in (index - 2, index - 1, index + 1, index + 2)
    )


# --- the end -------------------------------------------------------------------------------


def title_end(
    form_type: str,
    code: str,
    layout: Layout,
    pages: Pages,
    headings: list[Heading],
    start: TitleStart,
) -> int:
    """Where a section found by its title ends (spec 4.6; Savya's decisions of 2026-10-07).

    By the filer's cross-reference index where it has one that places the section (`end_by_index`),
    else at the first top-level end heading (`end_by_vocabulary`), else at the end of the text.
    A heading the filer's contents lists as a subsection of the section is nested (`is_listed`):
    it is passed over by every rule, and an end that lands on one goes on to the next end heading.
    """
    listed = contents_subsections(layout, _TITLES[(form_type, code)], start.offset)
    ends = EndContext(form_type, layout, pages, headings, start, listed)
    end = end_by_index(ends, code) or end_by_vocabulary(ends) or len(layout.text)
    while is_listed(ends, end):
        end = end_by_vocabulary(ends, after=end) or len(layout.text)
    return end


@dataclass(frozen=True)
class EndContext:
    """What the end rules read: the filing, its pages, its Item headings, the section's start."""

    form_type: str
    layout: Layout
    pages: Pages
    headings: list[Heading]
    start: TitleStart
    listed: frozenset[str] = frozenset()  # the subsections the filer's contents lists (4.6)

    @cached_property
    def index_span(self) -> tuple[int, int] | None:
        """Where the cross-reference index is (`index_span`), found once per filing."""
        return index_span(self.layout.text)

    @property
    def own_key(self) -> str:
        """The section's title, squashed and cut: what its own page headers begin with."""
        return squash(self.start.title)[:OWN_TITLE_KEY]

    @property
    def item_starts(self) -> set[int]:
        """Where the titled "Item N" headings start."""
        return {heading.start for heading in drop_running_headers(self.headings)}


def end_by_vocabulary(ends: EndContext, after: int = -1) -> int | None:
    """The first end heading after the start (and after `after`) that is top-level (rule A).

    An end heading is an Item heading or a heading-like block that begins with the end vocabulary
    (`_END_VOCABULARY`); the section's own title repeated as a page header is not one, nor is a
    subsection the filer's contents lists.
    """
    item_starts = ends.item_starts
    for block in end_headings(ends, item_starts):
        if block > after and top_level(ends, block, item_starts):
            return block
    return None


def end_headings(ends: EndContext, item_starts: set[int]) -> list[int]:
    """The blocks after the start that could end the section, in order (spec 4.6)."""
    text, starts = ends.layout.text, ends.layout.block_starts
    found = []
    for block in starts[bisect_right(starts, ends.start.offset) :]:
        if squash(text[block : block + 60]).startswith(ends.own_key) or is_listed(ends, block):
            continue
        if block in item_starts or (
            _END_VOCABULARY.match(text, block) and is_heading_like(text, starts, block)
        ):
            found.append(block)
    return found


def is_heading_like(text: str, block_starts: tuple[int, ...], block: int) -> bool:
    """Whether a block reads as a heading: short, in capitals, or a run-in title ("X. Text")."""
    content = text[block : block_end(block_starts, block, len(text))]
    return (
        len(content) <= HEADING_BLOCK_CHARS
        or content[:40].isupper()
        or content.split(". ", 1)[0][:HEADING_BLOCK_CHARS] != content[:HEADING_BLOCK_CHARS]
    )


def top_level(ends: EndContext, block: int, item_starts: set[int]) -> bool:
    """Whether an end heading ends the section, not a part of it (Savya, 2026-10-07).

    In this order, and the order matters: (1) nested, when the section's own title repeats as a
    page header after it, is never top-level, whatever else holds (Intel's 7A block sits under
    MD&A page headers); (2) an "Item N" heading is top-level; (3) so is a block that is exactly an
    SEC Item title (McDonald's SELECTED FINANCIAL DATA); (4) otherwise a heading is top-level when
    it is printed at least as prominently as the section's own title.
    """
    if is_nested(ends, block):
        return False
    if block in item_starts:
        return True
    if is_sec_title(ends.form_type, ends.layout, block):
        return True
    looks = ends.layout.looks
    return is_prominent(looks.get(block), looks.get(ends.start.offset))


def is_nested(ends: EndContext, block: int) -> bool:
    """Whether the section's own title repeats as a page header after `block` (decision 2).

    Only a repeat on a page after `block`'s page counts, within `NESTING_WINDOW` characters. An
    entry of the filer's cross-reference index is not a page header (Intel's index lists "Item 2.
    | Management's Discussion and Analysis ..." as a cell of its own), so the index is left out.
    """
    text, starts = ends.layout.text, ends.layout.block_starts
    page = ends.pages.index_at(block)
    window = starts[bisect_right(starts, block) : bisect_right(starts, block + NESTING_WINDOW - 1)]
    index = ends.index_span
    return any(
        ends.pages.index_at(b) > page
        and not (index is not None and index[0] <= b < index[1])
        and squash(text[b : b + 60]).startswith(ends.own_key)
        for b in window
    )


def contents_subsections(layout: Layout, pattern: re.Pattern[str], before: int) -> frozenset[str]:
    """The subsections the filer's contents lists under the section's own row (spec 4.6).

    Every title heading before `before` (the section's start in the body) is a contents row;
    `listed_under` reads the rows that hang under it. Squashed and cut, so a heading can be
    compared with them whatever its quotes, dashes and spacing.
    """
    keys: set[str] = set()
    for block in layout.block_starts:
        if block >= before:
            break
        found = match_title(layout, block, pattern)
        if found is not None:
            keys.update(listed_under(layout, block, found.block_end))
    return frozenset(keys)


def listed_under(layout: Layout, header: int, header_end: int) -> list[str]:
    """The titles of the contents rows that hang under a contents row (spec 4.6).

    A row is a title block and its page cell ("Non-GAAP Financial Measures" | "45"); Part and
    page cells may follow the header itself (Morgan Stanley's "I | 2 | 1"). The rows under it are
    printed less prominently than it (smaller or plainer: `is_prominent`) and end at the first
    row that is not: Intel's next group "Risk Factors and Other Key Information", Morgan Stanley's
    bold "Quantitative and Qualitative Disclosures about Risk". A header with no such rows lists
    nothing, as in a flat list where every row looks the same.
    """
    text, starts = layout.text, layout.block_starts
    rest = starts[bisect_right(starts, header_end - 1) :][:SUBSECTION_ROWS_MAX]
    look = layout.looks.get(header)
    keys: list[str] = []
    at = 0
    while at < len(rest) and is_page_cell(text, starts, rest[at]):
        at += 1
    while at + 1 < len(rest):
        title, cell = rest[at], rest[at + 1]
        if (
            is_page_cell(text, starts, title)
            or not is_page_cell(text, starts, cell)
            or is_prominent(layout.looks.get(title), look)
        ):
            break
        key = squash(text[title : block_end(starts, title, len(text))])[:SUBSECTION_KEY_CHARS]
        if len(key) >= SUBSECTION_MIN_KEY:
            keys.append(key)
        at += 2
        while at < len(rest) and is_page_cell(text, starts, rest[at]):
            at += 1
    return keys


def is_listed(ends: EndContext, block: int) -> bool:
    """Whether a heading is a subsection the filer's contents lists under the section (4.6).

    Such a heading is nested whatever it looks like or says, as a heading under the section's own
    page headers is (`is_nested`): Intel's "Non-GAAP Financial Measures" is in the MD&A.
    """
    key = squash(ends.layout.text[block : block + 2 * SUBSECTION_KEY_CHARS])
    return any(key.startswith(listed) for listed in ends.listed)


def is_sec_title(form_type: str, layout: Layout, block: int) -> bool:
    """Whether a block is exactly one of the form's Item titles (decision 3, 2026-10-07)."""
    content = layout.text[block : block_end(layout.block_starts, block, len(layout.text))]
    return _SEC_TITLES[form_type].fullmatch(content.strip()) is not None


def is_prominent(candidate: Look | None, start: Look | None) -> bool:
    """Whether a heading is printed at least as prominently as the section's title (spec 4.6).

    Not smaller, and not plainer: bold and capitals where the title has them. An unknown look
    does not count against a heading.
    """
    if candidate is None or start is None:
        return True
    if candidate.size is not None and start.size is not None and candidate.size + 0.01 < start.size:
        return False
    return candidate.bold >= start.bold and candidate.caps >= start.caps


def end_by_index(ends: EndContext, code: str) -> int | None:
    """The end from the filer's cross-reference index (spec 4.6, rule C*), or None.

    The index's page range for the Item holding the start page chooses the last page; the end is
    the first end heading or prominent heading on it, or the next page's first block. A range that
    begins before the start page is the filer's span for several things (McDonald's "Pages 3-33"):
    it is cut at the next of Items 1-9 the index puts inside it whose heading is top-level. An
    entry that is one page and no range ("Page 8") is a start page only (`end_at_next_item`).
    """
    pages, text = ends.pages, ends.layout.text
    index = index_ranges(text, ends.form_type)
    start_page = pages.number_at(ends.start.offset)
    if code not in index or start_page is None:
        return None
    run = merged_range(index[code], start_page)
    if run is None:
        return None
    if is_start_page_only(index[code]):
        return end_at_next_item(ends, index, code, start_page)
    first, last = run
    if first < start_page and (capped := cap_wide_range(ends, index, code, start_page, last)):
        return capped
    found = end_on_page(ends, last, both=True)
    if found is not None:
        return found
    following = pages.start_of(last + 1)
    return page_top(ends.layout, following) if following is not None else None


def cap_wide_range(
    ends: EndContext,
    index: dict[str, list[tuple[int, int]]],
    code: str,
    start_page: int,
    last: int,
) -> int | None:
    """The first top-level heading of a later Item that the index puts inside a wide range."""
    later = sorted(
        (min(a for a, _ in ranges if a > start_page), other)
        for other, ranges in index.items()
        if other != code
        and _FIRST_NINE_ITEMS.fullmatch(other)
        and any(start_page < a <= last for a, _ in ranges)
    )
    item_starts = ends.item_starts
    for page, _ in later:
        found = end_on_page(ends, page, both=False)
        if found is not None and top_level(ends, found, item_starts):
            return found
    return None


def is_start_page_only(ranges: list[tuple[int, int]]) -> bool:
    """Whether an Item's index entry is one page and no range (McDonald's "Page 8").

    The filer then says where the Item starts, not where it stops: the page is a start page only.
    """
    return len(set(ranges)) == 1 and ranges[0][0] == ranges[0][1]


def end_at_next_item(
    ends: EndContext, index: dict[str, list[tuple[int, int]]], code: str, start_page: int
) -> int | None:
    """The end of a section whose index entry is a start page only (spec 4.6, Savya 2026-10-08).

    The section ends at the start of the next of Items 1-9 in page order, found on that Item's
    start page as rule C* does (`end_on_page`). An Item whose page has no end heading is nested in
    the section (McDonald's Item 7A is a part of its MD&A), so the next Item's page is tried.
    """
    pages = sorted(
        {
            min(a for a, _ in ranges if a > start_page)
            for other, ranges in index.items()
            if other != code
            and _FIRST_NINE_ITEMS.fullmatch(other)
            and any(a > start_page for a, _ in ranges)
        }
    )
    for page in pages:
        found = end_on_page(ends, page, both=True)
        if found is not None:
            return found
    return None


def end_on_page(ends: EndContext, number: int, *, both: bool) -> int | None:
    """The end heading on page `number`, up to the first block of the next page (rule C*).

    The first end heading there; with `both`, the earlier of that and the first block printed at
    least as prominently as the section's title.
    """
    layout, pages, start = ends.layout, ends.pages, ends.start.offset
    begin = pages.start_of(number) or start
    following = pages.start_of(number + 1)
    stop = following if following is not None else len(layout.text)
    item_starts = ends.item_starts
    vocabulary = [b for b in end_headings(ends, item_starts) if begin <= b <= stop]
    found = vocabulary[:1]
    if both:
        start_look = layout.looks.get(start)
        prominent = [
            b
            for b in starts_between(layout.block_starts, max(begin, start + 1) - 1, stop)
            if b > start
            and is_prominent(layout.looks.get(b), start_look)
            and not layout.text.startswith(_CONTENTS_HEADER, b)
            and not is_listed(ends, b)
        ]
        found += prominent[:1]
    return min(found) if found else None


def page_top(layout: Layout, position: int) -> int | None:
    """The first block at or after `position` that is not a "Table of Contents" page header."""
    starts = layout.block_starts
    for block in starts[bisect_right(starts, position - 1) :]:
        if not layout.text.startswith(_CONTENTS_HEADER, block):
            return block
    return None


def index_span(text: str) -> tuple[int, int] | None:
    """Where the filer's cross-reference index is: from its last title, `INDEX_REGION_CHARS` on."""
    marks = [match.start() for match in _INDEX_TITLE.finditer(text)]
    return (marks[-1], marks[-1] + INDEX_REGION_CHARS) if marks else None


def index_ranges(text: str, form_type: str) -> dict[str, list[tuple[int, int]]]:
    """Every Item's page ranges in the filing's cross-reference index (the last one in the text).

    "Item 1A. Risk Factors 26-33" gives 1A [(26, 33)]; in a 10-Q, the Items after "Part II" are
    Part II's. Letters in brackets ("(a)") are dropped so they are not read as pages.
    """
    span = index_span(text)
    if span is None:
        return {}
    region = text[span[0] : span[1]]
    entries = list(_INDEX_ITEM.finditer(region))
    part = "I"
    ranges: dict[str, list[tuple[int, int]]] = {}
    for position, entry in enumerate(entries):
        before = region[(entries[position - 1].end() if position else 0) : entry.start()]
        if form_type == "10-Q" and _INDEX_PART_II.search(before):
            part = "II"
        number = entry.group(1).upper()
        code = number if form_type == "10-K" else f"{part}.{number}"
        end = entries[position + 1].start() if position + 1 < len(entries) else len(region)
        segment = _INDEX_NOTE_LETTER.sub(" ", region[entry.end() : end])
        found = [(int(a), int(b or a)) for a, b in _PAGE_RANGE.findall(segment)]
        ranges.setdefault(code, []).extend(found)
    return ranges


def merged_range(ranges: list[tuple[int, int]], start_page: int) -> tuple[int, int] | None:
    """The run of an Item's ranges, gaps of at most one page merged, that holds the start page."""
    runs: list[list[int]] = []
    for first, last in sorted(ranges):
        if runs and first <= runs[-1][1] + MAX_INDEX_GAP_PAGES + 1:
            runs[-1][1] = max(runs[-1][1], last)
        else:
            runs.append([first, last])
    return next(((a, b) for a, b in runs if a <= start_page <= b), None)


# --------------------------------------------------------------------------------------
# The result (spec 2)
# --------------------------------------------------------------------------------------


def item_result(
    form_type: str,
    code: str,
    candidate: Candidate | None,
    reason: WarningCode | None,
    text: str,
    by_title: bool = False,
) -> ItemResult:
    """The ItemResult for one code: found with its section, or the status the reason names."""
    if reason is None and candidate is not None:
        return ItemResult(code, "found", section(code, candidate, text, by_title))
    if reason == "combined" and candidate is not None:
        return ItemResult(code, "combined", combined_into=owner(form_type, candidate))
    if reason == "pointer" or reason == "by_reference":
        return ItemResult(code, reason)
    return ItemResult(code, "not_found")


def section(code: str, candidate: Candidate, text: str, by_title: bool = False) -> Section:
    """A found section: the slice of the visible text from its heading to the next (spec 3).

    A section found by its title (spec 4.6) says so in `parse_method` and scores lower (4.7).
    """
    start, end = candidate.heading.start, candidate.end
    return Section(
        item_code=code,
        title=candidate.heading.title,
        text=text[start:end],
        char_start=start,
        char_end=end,
        char_count=end - start,
        parse_method="section_title" if by_title else "heading",
        parse_confidence=TITLE_CONFIDENCE if by_title else HEADING_CONFIDENCE,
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
