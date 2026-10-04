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


@dataclass(frozen=True)
class Disagreement:
    doc_id: str
    code: str
    kind: str  # missing, length, start, end, body_for_pointer, error; "info:..." when not asserted
    detail: str


def anchor_note(anchor: str, text: str) -> str:
    """Where our anchor is in edgartools' text: a different boundary, or a different section."""
    squashed = squash(text)
    at = squashed.find(squash(anchor))
    if at == -1:
        return "not anywhere in its text"
    return f"found {at} of {len(squashed)} letters and digits into its text"


def compare_item(label: dict[str, Any], text: str | None) -> list[tuple[str, str]]:
    """What differs between one label and what edgartools returned for the Item, as (kind, detail).

    `text` is edgartools' text for the Item, or None when it has no such section. A label in the
    heading convention (spec 4.3) has headings for anchors, so only its length is compared.
    """
    found = len(text or "")
    status = label["status"]
    heading_anchors = label.get("via") == "heading" and label.get("anchors") != "body"
    if status == "present":
        if not text or not text.strip():
            return [
                ("missing", f"labelled present ({label['chars']} chars); edgartools has no text")
            ]
        problems = []
        low, high = LENGTH_RANGE
        ratio = found / label["chars"]
        if not low <= ratio <= high:
            problems.append(
                ("length", f"{found} chars against {label['chars']} labelled ({ratio:.2f}x)")
            )
        if heading_anchors:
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
    doc_id: str, items: dict[str, dict[str, Any]], texts: dict[str, str | None]
) -> list[Disagreement]:
    """Compare every labelled Item of one document with edgartools' texts, keyed by our codes.

    Labels with `required: false` and Items labelled `not_labelled` are not asserted, so what they
    produce is prefixed `info:`.
    """
    found: list[Disagreement] = []
    for code, label in items.items():
        not_asserted = label.get("required", True) is False or label["status"] == "not_labelled"
        for kind, detail in compare_item(label, texts.get(code)):
            found.append(
                Disagreement(doc_id, code, f"info:{kind}" if not_asserted else kind, detail)
            )
    return found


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


def run(doc_ids: list[str] | None, show_all: bool) -> int:
    sys.path.insert(0, str(ROOT))
    from tests.helpers import FilingDocuments, ItemLabels

    documents, labels = FilingDocuments(), ItemLabels().documents
    selected = doc_ids or sorted(labels)
    unknown = [doc_id for doc_id in selected if doc_id not in labels]
    if unknown:
        sys.stderr.write(f"error: unknown fixture ids {unknown}\n")
        return 2
    everything: list[Disagreement] = []
    for doc_id in selected:
        form = labels[doc_id]["form"]
        started = time.perf_counter()
        try:
            texts = edgartools_texts(documents.read(doc_id), form)
        except Exception as exc:
            everything.append(Disagreement(doc_id, "-", "error", f"{type(exc).__name__}: {exc}"))
            continue
        took = time.perf_counter() - started
        found = compare_document(doc_id, labels[doc_id]["items"], texts)
        sys.stdout.write(f"{doc_id}: {len(found)} differences ({took:.1f}s)\n")
        everything.extend(found)
    shown = [d for d in everything if show_all or not d.kind.startswith("info:")]
    sys.stdout.write(f"\n{len(shown)} disagreements with expected_items.yaml\n")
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
