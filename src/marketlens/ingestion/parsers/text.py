"""The text space of the Item parser: what a reader of a filing sees.

`visible_text` is the only text the parser works in. Section offsets are offsets into its result,
and expected_items.yaml is cut from it, so a change here changes every label's meaning.
"""

import re
from html.parser import HTMLParser

# Content of these tags is never shown. Elements with an inline `display:none` are hidden too.
_HIDDEN_TAGS = frozenset({"script", "style", "head", "title", "ix:header"})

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


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._open: list[tuple[str, bool]] = []  # (tag, whether it hides what it contains)
        self._hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        hides = tag in _HIDDEN_TAGS or "display:none" in style
        if tag not in _VOID_TAGS:
            self._open.append((tag, hides))
            self._hidden += hides
        if tag in _BOUNDARY_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        # Close the nearest open tag of this name and, with it, everything left open inside it.
        # A stray end tag with no open partner is ignored.
        for position in range(len(self._open) - 1, -1, -1):
            if self._open[position][0] == tag:
                self._hidden -= sum(hides for _, hides in self._open[position:])
                del self._open[position:]
                break
        if tag in _BOUNDARY_TAGS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self.parts.append(data)


def visible_text(document: bytes) -> str:
    """The text of a filing as a reader sees it, with every run of whitespace as one space.

    Scripts, styles, the head, hidden elements (`display:none`) and the inline XBRL header are
    dropped. Block tags and table cells separate words; inline tags do not, so
    `<b>Item</b><i>1A</i>` reads `Item1A`. No-break spaces count as whitespace. The result has no
    leading or trailing space, and no Markdown: tables are plain cell text in row order.
    """
    parser = _VisibleTextParser()
    parser.feed(decode_document(document))
    parser.close()
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def squash(text: str) -> str:
    """Letters and digits only, lower case: a key that ignores quotes, dashes and spacing."""
    return re.sub(r"[^0-9a-z]", "", text.casefold())
