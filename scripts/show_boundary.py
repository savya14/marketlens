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
    from tests.helpers import locate_label

    located = locate_label(text, label)
    if located is None:
        return None
    start, end = located
    return (
        f"{doc_id}  Item {code}  via {label['via']}  labelled {label['chars']} characters "
        f"(document has {len(text)})\n"
        f"\nSTART at offset {start}\n{render_boundary(text, start, width)}\n"
        f"\nEND at offset {end}\n{render_boundary(text, end, width)}\n"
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
