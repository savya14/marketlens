"""The text space of the Item parser: what a reader of a filing sees.

`visible_text` is the only text the parser works in. Section offsets are offsets into its result,
and expected_items.yaml is cut from it, so a change here changes every label's meaning.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import NamedTuple

# Content of these tags is never shown. Elements with an inline `display:none` are hidden too.
_HIDDEN_TAGS = frozenset({"script", "style", "head", "title", "ix:header"})

# Text inside these tags is bold, unless a font-weight in the style says otherwise.
_BOLD_TAGS = frozenset({"b", "strong", "h1", "h2", "h3", "h4", "h5", "h6"})

# Inline styles, read with the spaces taken out and in lower case.
_PAGE_BREAK = re.compile(r"(?:page-)?break-(?:before|after):(?:always|page)")
_FONT_SIZE = re.compile(r"font-size:(?P<number>\d+(?:\.\d+)?|\.\d+)(?P<unit>pt|px)")
_FONT_WEIGHT = re.compile(r"font-weight:(?P<weight>[a-z0-9]+)")
_PX_TO_PT = 0.75

# A block's first letters are capitals when the first 20 letters within its first 40 characters are.
_CAPS_CHARS, _CAPS_LETTERS = 40, 20

# These tags end a word: a block starts or ends, or a table cell does. Inline tags do not.
_BOUNDARY_TAGS = frozenset(
    {"div", "p", "br", "tr", "td", "th", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "hr"}
    | {"center", "ul", "ol", "dl", "dt", "dd", "blockquote", "pre", "section", "article"}
)

_VOID_TAGS = frozenset({"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr"})


def decode_document(document: bytes) -> str:
    """UTF-8, or windows-1252 when the bytes are not valid UTF-8. Never raises."""
    try:
        return document.decode("utf-8")
    except UnicodeDecodeError:
        return document.decode("windows-1252", errors="replace")


class _Style(NamedTuple):
    """The font of a run of text, as its open tags set it."""

    size: float | None  # points; None when no tag gives a size in pt or px
    bold: bool


_PLAIN = _Style(None, False)


@dataclass(frozen=True)
class Look:
    """How a block's first words are printed: what the title fallback compares (spec 4.6)."""

    size: float | None  # font size in points; None when the filing does not give one
    bold: bool
    caps: bool  # its first letters are capitals


@dataclass(frozen=True)
class Layout:
    """The visible text with what the eye sees besides the words: blocks, looks and pages."""

    text: str  # the same string as `visible_text`
    block_starts: tuple[int, ...]
    looks: Mapping[int, Look]  # the look at each block start that has text from a tag
    page_starts: tuple[int, ...]  # the first block of each page after the first, in order


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str | None] = []  # text, or None where a block starts or ends
        self.styles: list[_Style | None] = []  # the style of each part (None for a boundary)
        self.page_breaks: list[int] = []  # indexes into `parts` where a page break comes
        self._open: list[tuple[str, bool, _Style]] = []  # (tag, whether it hides, its style)
        self._hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        hides = tag in _HIDDEN_TAGS or "display:none" in style
        if _PAGE_BREAK.search(style):
            self.page_breaks.append(len(self.parts))
        if tag not in _VOID_TAGS:
            inherited = self._open[-1][2] if self._open else _PLAIN
            self._open.append((tag, hides, _own_style(tag, style, inherited)))
            self._hidden += hides
        if tag in _BOUNDARY_TAGS:
            self._boundary()

    def handle_endtag(self, tag: str) -> None:
        # Close the nearest open tag of this name and, with it, everything left open inside it.
        # A stray end tag with no open partner is ignored.
        for position in range(len(self._open) - 1, -1, -1):
            if self._open[position][0] == tag:
                self._hidden -= sum(hides for _, hides, _ in self._open[position:])
                del self._open[position:]
                break
        if tag in _BOUNDARY_TAGS:
            self._boundary()

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self.parts.append(data)
            self.styles.append(self._open[-1][2] if self._open else _PLAIN)

    def _boundary(self) -> None:
        self.parts.append(None)
        self.styles.append(None)


def _own_style(tag: str, style: str, inherited: _Style) -> _Style:
    """The style inside a tag: its own font size and weight, else the enclosing tag's."""
    size, bold = inherited
    if tag in _BOLD_TAGS:
        bold = True
    if (found := _FONT_SIZE.search(style)) is not None:
        number = float(found.group("number"))
        size = number * _PX_TO_PT if found.group("unit") == "px" else number
    if (weight := _FONT_WEIGHT.search(style)) is not None:
        value = weight.group("weight")
        bold = value in ("bold", "bolder") or (value.isdigit() and int(value) >= 600)
    return _Style(size, bold)


_WORD_OR_SPACE = re.compile(r"(\s+)|(\S+)")


def _collapse(parser: _VisibleTextParser) -> Layout:
    """Join the parts with every run of whitespace as one space, and note where blocks start.

    A None part is a block boundary: it separates words like whitespace does. The offset of the
    first word after a boundary (and of the first word of all) is a block start. The style of the
    part a block starts in is its look, and the first block after a page break starts a page.
    """
    pieces: list[str] = []
    starts: list[int] = []
    styles: dict[int, _Style] = {}
    page_starts: list[int] = []
    breaks = set(parser.page_breaks)
    length = 0
    space = block = page = False  # whitespace, a boundary, a page break since the last word
    for index, (part, style) in enumerate(zip(parser.parts, parser.styles, strict=True)):
        page = page or index in breaks
        if part is None:
            space = block = True
            continue
        for match in _WORD_OR_SPACE.finditer(part):
            if match.group(1):
                space = True
                continue
            if space and length:
                pieces.append(" ")
                length += 1
            if block or not length:
                starts.append(length)
                if style is not None:
                    styles[length] = style
                if page and length:
                    page_starts.append(length)
                page = False
            pieces.append(match.group(2))
            length += len(match.group(2))
            space = block = False
    text = "".join(pieces)
    looks = {
        start: Look(size, bold, _starts_in_capitals(text, start))
        for start, (size, bold) in styles.items()
    }
    return Layout(text, tuple(starts), looks, tuple(page_starts))


def _starts_in_capitals(text: str, start: int) -> bool:
    """Whether the first letters at `start` (20 within 40 characters) are all capitals."""
    letters = [char for char in text[start : start + _CAPS_CHARS] if char.isalpha()]
    return bool(letters) and "".join(letters[:_CAPS_LETTERS]).isupper()


def visible_layout(document: bytes) -> Layout:
    """`visible_text(document)` with its block starts, each block's look, and where pages start.

    The Item parser needs the block starts because a heading is a block that begins with "Item"
    (spec 4.1); the title fallback compares how headings are printed and reads page numbers
    (spec 4.6). A page starts at the first block after an element whose inline style breaks the
    page (`page-break-before` or `-after: always`). The text is the same string as `visible_text`.
    """
    parser = _VisibleTextParser()
    parser.feed(decode_document(document))
    parser.close()
    return _collapse(parser)


def visible_text_and_blocks(document: bytes) -> tuple[str, tuple[int, ...]]:
    """`visible_text(document)` and the offsets in it where a block (a paragraph, a cell) starts."""
    layout = visible_layout(document)
    return layout.text, layout.block_starts


def visible_text(document: bytes) -> str:
    """The text of a filing as a reader sees it, with every run of whitespace as one space.

    Scripts, styles, the head, hidden elements (`display:none`) and the inline XBRL header are
    dropped. Block tags and table cells separate words; inline tags do not, so
    `<b>Item</b><i>1A</i>` reads `Item1A`. No-break spaces count as whitespace. The result has no
    leading or trailing space, and no Markdown: tables are plain cell text in row order.
    """
    return visible_text_and_blocks(document)[0]


def squash(text: str) -> str:
    """Letters and digits only, lower case: a key that ignores quotes, dashes and spacing."""
    return re.sub(r"[^0-9a-z]", "", text.casefold())
