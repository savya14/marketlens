"""Run edgartools on the 30 fixture filings and print where it disagrees with expected_items.yaml.

A hand-run comparison, not part of the test suite and not part of the parser. edgartools is the
coverage baseline of ADR-013: a mature library that reads the same documents, so a disagreement is
either a mistake in our labels, a mistake in edgartools, or a layout one of them handles better. The
labels are never changed because of this output; read the list and decide.

    make baseline                       # all 30 fixtures
    make baseline ARGS="--all"          # also the Items the labels do not assert
    make baseline ARGS="ms-10k-2019-02-26 ge-10q-2024-04-23"

edgartools lives in the `baseline` dependency group, which CI does not install, so it is imported
only when a document is parsed and the pure comparison functions below can be tested without it.
It runs offline: it parses the stored HTML and never calls the SEC.
"""

import argparse
import sys
import time
import warnings
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from marketlens.ingestion.parsers.text import squash

ROOT = Path(__file__).resolve().parents[1]

# Where each of our Item codes sits in edgartools' section table: (Part, Item).
EDGARTOOLS_ITEMS: dict[str, dict[str, tuple[str, str]]] = {
    "10-K": {
        "1": ("I", "1"),
        "1A": ("I", "1A"),
        "7": ("II", "7"),
        "7A": ("II", "7A"),
        "8": ("II", "8"),
    },
    "10-Q": {"I.2": ("I", "2"), "II.1A": ("II", "1A")},
}

# How far edgartools' length may be from the label's `chars` before it is reported. Wider than the
# parser tests allow, because edgartools renders tables as Markdown.
LENGTH_RANGE = (0.5, 2.0)
# A body this long for an Item we labelled as a pointer is worth a look.
SUBSTANTIAL = 3_000
# edgartools' text is found in ours by its first and last characters, squashed: the largest window
# that occurs exactly once wins.
WINDOWS = (200, 100, 50)
# Room for page furniture between edgartools' boundary and ours, in squashed characters, on either
# side of our start and before our end, beyond the heading it may leave out. The spec's limit on a
# delta.
FURNITURE = 200


@dataclass(frozen=True)
class Disagreement:
    doc_id: str
    code: str
    # missing, length, start, end, unlocated, body_for_pointer, error; "info:..." when not asserted
    kind: str
    detail: str


@dataclass(frozen=True)
class Span:
    """A labelled section and edgartools' text for it, in squashed characters of visible_text."""

    start: int  # our start boundary
    end: int  # our end boundary
    found: tuple[int, int] | None  # where edgartools' text starts and ends; None if not located


def squashed_offset(text: str, offset: int) -> int:
    """Where `offset` in `text` falls in `squash(text)`: the letters and digits before it."""
    return len(squash(text[:offset]))


def find_once(haystack: str, needle: str) -> int | None:
    """The index of `needle` in `haystack` if it occurs exactly once, else None."""
    at = haystack.find(needle)
    if at == -1 or haystack.find(needle, at + 1) != -1:
        return None
    return at


def locate_text(squashed_document: str, text: str) -> tuple[int, int] | None:
    """Where edgartools' `text` sits in our squashed document: (start, end), or None.

    The start is where its first WINDOWS characters occur, the end where its last ones end, each
    trying the windows largest first and taking the first that occurs exactly once.
    """
    squashed = squash(text)
    start = end = None
    for width in WINDOWS:
        if len(squashed) >= width and start is None:
            start = find_once(squashed_document, squashed[:width])
        if len(squashed) >= width and end is None:
            at = find_once(squashed_document, squashed[-width:])
            end = None if at is None else at + width
    if start is None or end is None or end <= start:
        return None
    return start, end


def boundary_problems(label: dict[str, Any], span: Span) -> list[tuple[str, str]]:
    """Whether edgartools' boundaries sit at ours, allowing for the headings and page furniture.

    Its start may be up to FURNITURE before ours (it may take in the page furniture in front of our
    heading) or up to our start heading plus FURNITURE after it (it may leave the heading out); its
    end may be up to FURNITURE before ours, or include the next heading.
    """
    assert span.found is not None
    off_start, off_end = span.found[0] - span.start, span.found[1] - span.end
    start_room = len(squash(label["start"])) + FURNITURE
    end_room = len(squash(label["end"]))
    problems = []
    if not -FURNITURE <= off_start <= start_room:
        allowed = f"-{FURNITURE} to +{start_room}"
        problems.append(("start", f"starts {off_start:+} from ours (allowed {allowed})"))
    if not -FURNITURE <= off_end <= end_room:
        allowed = f"-{FURNITURE} to +{end_room}"
        problems.append(("end", f"ends {off_end:+} from ours (allowed {allowed})"))
    return problems


def anchor_note(anchor: str, text: str) -> str:
    """Where our anchor is in edgartools' text: a different boundary, or a different section."""
    squashed = squash(text)
    at = squashed.find(squash(anchor))
    if at == -1:
        return "not anywhere in its text"
    return f"found {at} of {len(squashed)} letters and digits into its text"


def compare_item(
    label: dict[str, Any], text: str | None, span: Span | None = None
) -> list[tuple[str, str]]:
    """What differs between one label and what edgartools returned for the Item, as (kind, detail).

    `text` is edgartools' text for the Item, or None when it has no such section. A label in the
    heading convention (spec 4.3) is compared by its boundaries when `span` locates edgartools'
    text in ours, and by its length otherwise (`unlocated` when the text was looked for in vain).
    """
    found = len(text or "")
    status = label["status"]
    heading_anchors = label.get("anchors") != "body"
    if status == "present":
        if not text or not text.strip():
            return [
                ("missing", f"labelled present ({label['chars']} chars); edgartools has no text")
            ]
        if heading_anchors and span is not None and span.found is not None:
            return boundary_problems(label, span)
        problems = []
        low, high = LENGTH_RANGE
        ratio = found / label["chars"]
        if not low <= ratio <= high:
            problems.append(
                ("length", f"{found} chars against {label['chars']} labelled ({ratio:.2f}x)")
            )
        if heading_anchors:
            if span is not None:
                problems.append(("unlocated", "its first or last characters are not in our text"))
            return problems  # the anchors are headings, which edgartools' text may leave out
        if squash(label["start"]) not in squash(text[:2_000]):
            note = anchor_note(label["start"], text)
            problems.append(("start", f"does not begin with {label['start']!r}: {note}"))
        if squash(label["end"]) not in squash(text[-1_500:]):
            note = anchor_note(label["end"], text)
            problems.append(("end", f"does not end with {label['end']!r}: {note}"))
        return problems
    if status in {"pointer", "by_reference"} and found >= SUBSTANTIAL:
        return [("body_for_pointer", f"labelled {status}; edgartools returns {found} chars")]
    if status == "not_labelled" and found >= SUBSTANTIAL:
        return [("not_labelled_found", f"not asserted; edgartools returns {found} chars")]
    return []


def compare_document(
    doc_id: str,
    items: dict[str, dict[str, Any]],
    texts: dict[str, str | None],
    spans: dict[str, Span] | None = None,
) -> list[Disagreement]:
    """Compare every labelled Item of one document with edgartools' texts, keyed by our codes.

    `spans` holds, by code, where each present label and edgartools' text sit in our text. Labels
    with `required: false` and Items labelled `not_labelled` are not asserted, so what they produce
    is prefixed `info:`.
    """
    found: list[Disagreement] = []
    for code, label in items.items():
        not_asserted = label.get("required", True) is False or label["status"] == "not_labelled"
        for kind, detail in compare_item(label, texts.get(code), (spans or {}).get(code)):
            found.append(
                Disagreement(doc_id, code, f"info:{kind}" if not_asserted else kind, detail)
            )
    return found


def document_spans(
    text: str,
    items: dict[str, dict[str, Any]],
    texts: dict[str, str | None],
    locate: Callable[[str, dict[str, Any]], tuple[int, int] | None],
) -> dict[str, Span]:
    """Where each present heading-convention label, and edgartools' text for it, sit in `text`.

    `text` is the fixture's visible_text and `locate` finds a label's boundaries in it
    (tests.helpers.locate_label). A label edgartools has no text for gets no span.
    """
    squashed = squash(text)
    spans: dict[str, Span] = {}
    for code, label in items.items():
        if label["status"] != "present" or label.get("anchors") == "body":
            continue
        bounds, item_text = locate(text, label), texts.get(code)
        if bounds is None or not item_text:
            continue
        start, end = (squashed_offset(text, at) for at in bounds)
        spans[code] = Span(start, end, locate_text(squashed, item_text))
    return spans


def pick_section(sections: dict[str, Any], part: str, item: str) -> Any | None:
    """The edgartools section for (Part, Item): by its key, else by its part and item attributes."""
    key = f"part_{part.lower()}_item_{item.lower()}"
    if key in sections:
        return sections[key]
    for section in sections.values():
        if (
            getattr(section, "part", None) == part
            and str(getattr(section, "item", "")).upper() == item
        ):
            return section
    return None


def edgartools_texts(document: bytes, form: str) -> dict[str, str | None]:
    """Our Item codes mapped to edgartools' text for each, parsing `document` with edgartools."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from edgar.documents import HTMLParser, ParserConfig  # the `baseline` group

        html = document.decode("utf-8", errors="replace")
        sections = HTMLParser(ParserConfig(form=form)).parse(html).sections
    texts: dict[str, str | None] = {}
    for code, (part, item) in EDGARTOOLS_ITEMS[form].items():
        section = pick_section(sections, part, item)
        texts[code] = section.text() if section is not None else None
    return texts


def offsets(span: Span) -> str:
    """edgartools' start and end minus ours, signed, for the report."""
    assert span.found is not None
    return f"{span.found[0] - span.start:+} {span.found[1] - span.end:+}"


def run(doc_ids: list[str] | None, show_all: bool) -> int:
    sys.path.insert(0, str(ROOT))
    from tests.helpers import FilingDocuments, ItemLabels, locate_label

    documents, labels = FilingDocuments(), ItemLabels().documents
    selected = doc_ids or sorted(labels)
    unknown = [doc_id for doc_id in selected if doc_id not in labels]
    if unknown:
        sys.stderr.write(f"error: unknown fixture ids {unknown}\n")
        return 2
    everything: list[Disagreement] = []
    located: list[tuple[str, str, Span]] = []
    for doc_id in selected:
        form, items = labels[doc_id]["form"], labels[doc_id]["items"]
        started = time.perf_counter()
        try:
            texts = edgartools_texts(documents.read(doc_id), form)
        except Exception as exc:
            everything.append(Disagreement(doc_id, "-", "error", f"{type(exc).__name__}: {exc}"))
            continue
        took = time.perf_counter() - started
        spans = document_spans(documents.text(doc_id), items, texts, locate_label)
        located.extend((doc_id, code, span) for code, span in spans.items())
        found = compare_document(doc_id, items, texts, spans)
        sys.stdout.write(f"{doc_id}: {len(found)} differences ({took:.1f}s)\n")
        everything.extend(found)
    sys.stdout.write("\nedgartools' boundaries minus ours, in letters and digits (start, end):\n")
    for doc_id, code, span in located:
        where = "unlocated" if span.found is None else offsets(span)
        sys.stdout.write(f"{doc_id:22} {code:6} {where}\n")
    shown = [d for d in everything if show_all or not d.kind.startswith("info:")]
    unlocated = sum(d.kind.endswith("unlocated") for d in shown)
    sys.stdout.write(
        f"\n{len(shown) - unlocated} disagreements with expected_items.yaml,"
        f" and {unlocated} labels whose edgartools text could not be located\n"
    )
    for d in shown:
        sys.stdout.write(f"{d.doc_id:22} {d.code:6} {d.kind:18} {d.detail}\n")
    counts = Counter(d.kind for d in shown)
    sys.stdout.write(
        "\nby kind: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())) + "\n"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare edgartools with expected_items.yaml.")
    parser.add_argument("doc_ids", nargs="*", help="fixture ids (default: all 30)")
    parser.add_argument(
        "--all", action="store_true", help="also show Items the labels do not assert"
    )
    args = parser.parse_args(argv)
    return run(args.doc_ids or None, args.all)


if __name__ == "__main__":
    raise SystemExit(main())
