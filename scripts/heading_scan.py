"""How far Item headings alone get: the share of downloaded filings whose required Items a plain
heading scan finds with a body of the expected size.

A hand-run measurement, not part of the test suite and not the parser. It is where the figures in
docs/specs/item-parser.md section 7 come from (ADR-013): about 81% of 10-Ks and 92% of 10-Qs. It
reads the filings table for what was downloaded and the documents in RAW_DATA_DIR, so it needs
`make up` and a database that `make download-filings` has filled. It never calls the SEC.

    uv run python scripts/heading_scan.py                 # both forms
    uv run python scripts/heading_scan.py --form 10-Q     # one form
    uv run python scripts/heading_scan.py --misses        # also list every filing that misses
    uv run python scripts/heading_scan.py --limit 50      # the first 50 of each form, to try it

Two scans, one per form, because they were built separately and the figures in the spec come from
them as they are:

* 10-K, a line scan. The document is cut into lines at block tags (table cells marked with `|`).
  A line that begins with `Item 1A`, `1B`, `1C`, `2`, `7`, `7A`, `8` or `9` is a heading. Item 1A
  is measured to the next 1B, 1C or 2, and Item 7 to the next 7A or 8; the size is the characters
  of the lines between, and the best occurrence counts, so a contents entry does not hide a body.
  A filing is a miss when its Item 1A is under 2,000 characters or its Item 7 under 3,000.
* 10-Q, a regex count over `visible_text`. A Part I Item 2 heading is `Item 2` and the MD&A title;
  mentions ("see Item 2 ...") are dropped. It is measured to the next `Item 3` or `Item 4`
  heading: Philip Morris has no Item 3, so Item 4 ends it too (a first version missed this and
  counted all 23 of its 10-Qs). A filing is a miss when the best gap is under 3,000 characters.
"""

import argparse
import asyncio
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from html.parser import HTMLParser
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.ingestion.parsers.text import visible_text  # noqa: E402

MIN_ITEM_1A = 2_000  # a 10-K whose Item 1A is shorter than this is a miss
MIN_ITEM_7 = 3_000  # ... or whose Item 7 is
MIN_MDA_10Q = 3_000  # a 10-Q whose Part I Item 2 is shorter than this is a miss
FORMS = ("10-K", "10-Q")

# --------------------------------------------------------------------------------------
# 10-K: the line scan
# --------------------------------------------------------------------------------------

BLOCK = {"div", "p", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "hr", "center"}
SKIP = {"script", "style", "title", "head"}
VOID = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr"}
HEADING_10K = re.compile(r"^[| ]*item\s*(1a|1b|1c|2|7a|7|8|9)\b", re.IGNORECASE)


class Lines(HTMLParser):
    """Cuts a document into lines at block tags and marks table cells with ` | `."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = [""]
        self.stack: list[tuple[str, bool]] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        style = dict(attrs).get("style") or ""
        hidden = tag in SKIP or tag == "ix:header" or "display:none" in style.replace(" ", "")
        if tag not in VOID:
            self.stack.append((tag, hidden))
            self.hidden += hidden
        if tag in BLOCK and not self.hidden:
            self.out.append("")
        if tag in ("td", "th") and not self.hidden:
            self.out[-1] += " | "

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                self.hidden -= sum(1 for _, hidden in self.stack[i:] if hidden)
                del self.stack[i:]
                break
        if tag in BLOCK and not self.hidden:
            self.out.append("")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.out[-1] += data


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def document_lines(html: str) -> list[str]:
    """The non-empty lines of a document, whitespace collapsed; a lone cell mark is not a line."""
    parser = Lines()
    parser.feed(html)
    parser.close()
    return [line for line in map(collapse, parser.out) if line and line != "|"]


def best_size(lines: list[str], code: str, enders: set[str]) -> int:
    """The characters from the best `Item <code>` heading line to the next heading in `enders`."""
    headings = [
        (i, match.group(1).upper())
        for i, line in enumerate(lines)
        if (match := HEADING_10K.search(line))
    ]
    best = 0
    for k, (start, found) in enumerate(headings):
        if found != code:
            continue
        end = next((i for i, other in headings[k + 1 :] if other in enders), None)
        if end is not None:
            best = max(best, sum(len(line) for line in lines[start:end]))
    return best


@dataclass(frozen=True)
class TenKScan:
    item_1a: int  # characters of the best Item 1A body, 0 if there is none
    item_7: int

    @property
    def covered(self) -> bool:
        return self.item_1a >= MIN_ITEM_1A and self.item_7 >= MIN_ITEM_7


def scan_10k(html: str) -> TenKScan:
    lines = document_lines(html)
    return TenKScan(
        item_1a=best_size(lines, "1A", {"1B", "1C", "2"}),
        item_7=best_size(lines, "7", {"7A", "8"}),
    )


# --------------------------------------------------------------------------------------
# 10-Q: the regex count
# --------------------------------------------------------------------------------------

# The dashes and the curly apostrophe are what filings use, so they are in the patterns on purpose.
SEPARATOR = r"[.:\s—–-]*"  # noqa: RUF001
APOSTROPHE = r"[’']"  # noqa: RUF001
MDA_TITLE = (
    rf"Management{APOSTROPHE}?s\s+Discussion\s+and\s+Analysis"
    r"(?:\s+of\s+Financial\s+Condition\s+and\s+Results\s+of\s+Operations)?"
)
HEADINGS_10Q = {
    "item_2": (r"Item\s*2\b", MDA_TITLE),
    "item_3": (
        r"Item\s*3\b",
        r"Quantitative\s+and\s+Qualitative\s+Disclosures?\s+About\s+Market\s+Risk",
    ),
    "item_4": (r"Item\s*4\b", r"Controls\s+and\s+Procedures"),
}
# What comes just before an Item in running text ("see Item 2", "in Part I, Item 2"): a mention.
MENTION = re.compile(
    r"(?:\bsee|refer to|\bin|under|\bof|\band|\bto|Part\s+I{1,2},|[“\"(,])\s*$", re.IGNORECASE
)


def headings_10q(text: str, name: str) -> list[tuple[int, int]]:
    """(start, end) of each heading of one kind in `text`, mentions dropped."""
    number, title = HEADINGS_10Q[name]
    return [
        (match.start(), match.end())
        for match in re.finditer(rf"{number}{SEPARATOR}({title})", text, re.IGNORECASE)
        if not MENTION.search(text[max(0, match.start() - 25) : match.start()])
    ]


def scan_10q(text: str) -> int:
    """The best gap, in characters, from a Part I Item 2 heading to the Item 3 or Item 4 after it.

    `text` is `visible_text` of the document. 0 when there is no such heading.
    """
    enders = sorted(start for name in ("item_3", "item_4") for start, _ in headings_10q(text, name))
    best = 0
    for _, end in headings_10q(text, "item_2"):
        following = next((start for start in enders if start > end), None)
        if following is not None:
            best = max(best, following - end)
    return best


# --------------------------------------------------------------------------------------
# The measurement
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Filing:
    ticker: str
    form: str
    filed: str
    accession: str
    path: Path


@dataclass(frozen=True)
class Outcome:
    filing: Filing
    covered: bool
    detail: str  # what was measured, for the list of misses


def scan_filing(filing: Filing) -> Outcome:
    data = filing.path.read_bytes()
    if filing.form == "10-K":
        scan = scan_10k(data.decode("utf-8", "replace"))
        detail = f"Item 1A {scan.item_1a:,}, Item 7 {scan.item_7:,} characters"
        return Outcome(filing, scan.covered, detail)
    gap = scan_10q(visible_text(data))
    return Outcome(filing, gap >= MIN_MDA_10Q, f"Part I Item 2 {gap:,} characters")


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def report(form: str, outcomes: list[Outcome], list_misses: bool) -> str:
    """The rate for one form and the misses by company."""
    covered = sum(outcome.covered for outcome in outcomes)
    rule = (
        f"an Item 1A of {MIN_ITEM_1A:,} characters or more and an Item 7 of {MIN_ITEM_7:,} or more"
        if form == "10-K"
        else f"a Part I Item 2 of {MIN_MDA_10Q:,} characters or more"
    )
    misses = [outcome for outcome in outcomes if not outcome.covered]
    lines = [
        f"{form}: {covered:,} of {len(outcomes):,} downloaded filings have {rule} "
        f"({percent(covered, len(outcomes))}); {len(misses):,} do not.",
    ]
    by_company: dict[str, list[Outcome]] = defaultdict(list)
    for outcome in outcomes:
        by_company[outcome.filing.ticker].append(outcome)
    counts = Counter(outcome.filing.ticker for outcome in misses)
    for ticker, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        lines.append(f"  {ticker:8} {count:>3} of {len(by_company[ticker])}")
    if list_misses:
        for outcome in sorted(misses, key=lambda o: (o.filing.ticker, o.filing.filed)):
            f = outcome.filing
            lines.append(f"  miss {f.ticker:8} {f.filed} {f.accession}  {outcome.detail}")
    return "\n".join(lines)


async def load_filings(form: str, raw_dir: Path, limit: int | None) -> list[Filing]:
    """The downloaded filings of the universe, oldest first per company."""
    from sqlalchemy import select

    from marketlens.core.config import get_settings
    from marketlens.db.models.company import Company
    from marketlens.db.models.filing import Filing as FilingRow
    from marketlens.db.session import create_engine, create_session_factory

    engine = create_engine(str(get_settings().database_url))
    try:
        query = (
            select(
                Company.ticker,
                FilingRow.form_type,
                FilingRow.filing_date,
                FilingRow.accession_no,
                FilingRow.raw_path,
            )
            .join(Company, Company.id == FilingRow.company_id)
            .where(
                Company.in_universe, FilingRow.form_type == form, FilingRow.raw_path.is_not(None)
            )
            .order_by(Company.ticker, FilingRow.filing_date)
        )
        async with create_session_factory(engine)() as session:
            rows = (await session.execute(query)).all()
    finally:
        await engine.dispose()
    filings = [
        Filing(ticker, form_type, filed.isoformat(), accession, raw_dir / str(raw_path))
        for ticker, form_type, filed, accession, raw_path in rows
        if (raw_dir / str(raw_path)).is_file()
    ]
    return filings[:limit]


def run(forms: tuple[str, ...], workers: int, limit: int | None, list_misses: bool) -> int:
    from marketlens.core.config import get_settings

    raw_dir = get_settings().raw_data_dir
    for form in forms:
        filings = asyncio.run(load_filings(form, raw_dir, limit))
        if not filings:
            sys.stderr.write(
                f"no downloaded {form} filings in {raw_dir}: run make download-filings\n"
            )
            return 1
        with Pool(workers) as pool:
            outcomes = pool.map(scan_filing, filings, chunksize=4)
        sys.stdout.write(report(form, outcomes, list_misses) + "\n\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure how far Item headings alone get.")
    parser.add_argument("--form", choices=FORMS, help="one form (default both)")
    parser.add_argument("--workers", type=int, default=4, help="processes (default 4)")
    parser.add_argument("--limit", type=int, help="only the first N filings of each form")
    parser.add_argument("--misses", action="store_true", help="list every filing that misses")
    args = parser.parse_args(argv)
    return run((args.form,) if args.form else FORMS, args.workers, args.limit, args.misses)


if __name__ == "__main__":
    raise SystemExit(main())
