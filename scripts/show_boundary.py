"""Print the text around the labelled start and end of one Item in one fixture, for spot-checks.

A hand-run reading aid, not part of the test suite and not part of the parser. It reads the label in
tests/fixtures/filings/expected_items.yaml, finds it in the fixture's `visible_text`, and shows 300
characters either side of the start and of the end, with their offsets, so you can see in a few
seconds whether the label sits where you would draw the line.

    uv run python scripts/show_boundary.py ms-10q-2019-05-03 I.2
    uv run python scripts/show_boundary.py pm-10k-2019-02-07 1A --width 600

The boundary is marked <<HERE>>. Offsets are 0-based indexes into `visible_text` of the fixture,
the same space as `Section.char_start` and `Section.char_end`. Offsets are printed without
separators so they can be pasted into a slice. Only Items labelled `present` have a boundary.

For a heading-convention label the start boundary is the start of this section's heading (the Item
heading, or for `via: section_title` the title) and the end boundary is the start of the next
section's heading (spec 4.3 and 4.6). For an
`anchors: body` label the start boundary is the start of the body's first words and the end
boundary is the end of its last words. When a label has a `start_delta` or `end_delta`, the
anchor's own offset and the delta are printed too.
"""

import argparse
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MARK = "<<HERE>>"
DEFAULT_WIDTH = 300


def render_boundary(text: str, offset: int, width: int = DEFAULT_WIDTH) -> str:
    """`width` characters either side of `offset` in `text`, with MARK at the boundary.

    Near either end of the text the side is shorter; nothing is padded.
    """
    before = text[max(0, offset - width) : offset]
    after = text[offset : offset + width]
    return f"{before}{MARK}{after}"


def describe(doc_id: str, code: str, label: dict[str, Any], text: str, width: int) -> str | None:
    """The report for one label, or None when its anchors are not in `text`."""
    from tests.helpers import locate_all, uses_heading_anchors

    found = locate_all(text, label)
    if not found:
        return None
    at = found[0]
    convention = "heading" if uses_heading_anchors(label) else "body"
    notes = [
        f"{side} anchor at {anchor}, {side}_delta {label[f'{side}_delta']:+d}"
        for side, anchor in (("start", at.start_at), ("end", at.end_at))
        if label.get(f"{side}_delta")
    ]
    return (
        f"{doc_id}  Item {code}  via {label['via']} ({convention} anchors)  "
        f"labelled {label['chars']} characters (document has {len(text)})\n"
        + "".join(f"{note}\n" for note in notes)
        + f"\nSTART at offset {at.start}\n{render_boundary(text, at.start, width)}\n"
        f"\nEND at offset {at.end}\n{render_boundary(text, at.end, width)}\n"
    )


def run(doc_id: str, item: str, width: int) -> int:
    sys.path.insert(0, str(ROOT))
    from tests.helpers import FilingDocuments, ItemLabels

    labels = ItemLabels().documents
    if doc_id not in labels:
        sys.stderr.write(f"error: unknown fixture {doc_id!r}; ids are {sorted(labels)}\n")
        return 2
    items = labels[doc_id]["items"]
    code = item.upper()
    if code not in items:
        sys.stderr.write(
            f"error: {doc_id} is a {labels[doc_id]['form']}; its Items are {list(items)}\n"
        )
        return 2
    label = items[code]
    if label["status"] != "present":
        sys.stderr.write(
            f"{doc_id} Item {code} is labelled {label['status']}: it has no boundary\n"
        )
        return 1
    report = describe(doc_id, code, label, FilingDocuments().text(doc_id), width)
    if report is None:
        sys.stderr.write(f"error: the anchors of {doc_id} Item {code} are not in the document\n")
        return 1
    sys.stdout.write(report)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Show the text around an Item's labelled boundaries."
    )
    parser.add_argument("fixture", help="fixture id, for example ms-10q-2019-05-03")
    parser.add_argument("item", help="Item code: 1, 1A, 7, 7A, 8, I.2 or II.1A")
    parser.add_argument(
        "--width", type=int, default=DEFAULT_WIDTH, help="characters either side (default 300)"
    )
    args = parser.parse_args(argv)
    return run(args.fixture, args.item, args.width)


if __name__ == "__main__":
    raise SystemExit(main())
