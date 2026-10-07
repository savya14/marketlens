"""The W3 coverage metric: run the Item parser over every downloaded 10-K and 10-Q and report.

A hand-run measurement, not part of the test suite. It is the figure the PRD's acceptance asks for
(FR-1.3: 95% of 10-Ks) and the figure spec section 7 defines: the share of filings whose required
Items (10-K 1A and 7, 10-Q I.2) all come back `found`. It reads the filings table for what was
downloaded and the documents in RAW_DATA_DIR (the loader of scripts/heading_scan.py), so it needs
`make up` and a database that `make download-filings` has filled. It never calls the SEC.

    uv run python scripts/item_coverage.py                # both forms
    uv run python scripts/item_coverage.py --form 10-K    # one form
    uv run python scripts/item_coverage.py --limit 50     # the first 50 of each form, to try it

For each form it prints the found rate of each required Item, the share of filings with all of
them, the same share without the by-reference filings (their Items are in an exhibit that is not
fetched yet), the misses by company and status, and two kinds of outlier worth reading: a section
over 40% of its document, and a filing whose sections are not in Item order.
"""

import argparse
import asyncio
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from multiprocessing import Pool
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.ingestion.parsers.items import parse_items  # noqa: E402
from marketlens.ingestion.parsers.models import (  # noqa: E402
    ITEM_CODES,
    REQUIRED_ITEMS,
    ParseResult,
)
from marketlens.ingestion.parsers.text import visible_text  # noqa: E402

FORMS = ("10-K", "10-Q")
LARGEST_SHARE = 0.40  # a section over this share of its document is an outlier
# A section under half or over twice its company's median for the same Item and form is an
# outlier, when the company has at least MEDIAN_MIN_FILINGS of them to take a median of.
MEDIAN_LOW, MEDIAN_HIGH = 0.5, 2.0
MEDIAN_MIN_FILINGS = 3


@dataclass(frozen=True)
class Measured:
    """What one filing's parse says, reduced to the numbers the report needs."""

    ticker: str
    form: str
    filed: str
    accession: str
    statuses: dict[str, str]  # each required Item code: its status
    largest: tuple[str, float] | None  # the section over LARGEST_SHARE of the document, if any
    order_broken: bool
    lengths: dict[str, int] = field(default_factory=dict)  # each found Item: its char_count


def largest_section(result: ParseResult, text_length: int) -> tuple[str, float] | None:
    """The found section with the largest share of the document, if it is over LARGEST_SHARE."""
    if not text_length or not result.sections:
        return None
    biggest = max(result.sections, key=lambda section: section.char_count)
    share = biggest.char_count / text_length
    return (biggest.item_code, share) if share > LARGEST_SHARE else None


def is_order_broken(result: ParseResult) -> bool:
    """Whether the found sections are not in Item order, or the parser rejected one for it."""
    codes = [section.item_code for section in result.sections]  # document order
    item_order = [code for code in ITEM_CODES[result.form_type] if code in codes]
    rejected = any(warning.code == "out_of_order" for warning in result.warnings)
    return codes != item_order or rejected


def measure_result(filing: Any, result: ParseResult, text_length: int) -> Measured:
    """One filing's row: required Item statuses and the two outlier checks."""
    statuses = {item.item_code: item.status for item in result.items}
    return Measured(
        ticker=filing.ticker,
        form=filing.form,
        filed=filing.filed,
        accession=filing.accession,
        statuses={code: statuses[code] for code in REQUIRED_ITEMS[result.form_type]},
        largest=largest_section(result, text_length),
        order_broken=is_order_broken(result),
        lengths={section.item_code: section.char_count for section in result.sections},
    )


def measure(filing: Any) -> Measured:
    """Parse one downloaded filing (in a worker process) and measure the result."""
    document = filing.path.read_bytes()
    result = parse_items(document, filing.form)
    return measure_result(filing, result, len(visible_text(document)))


def is_covered(row: Measured) -> bool:
    return all(status == "found" for status in row.statuses.values())


def is_by_reference(row: Measured) -> bool:
    return any(status == "by_reference" for status in row.statuses.values())


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def report(form: str, rows: list[Measured]) -> str:
    """The coverage of one form: rates, misses by company and status, outliers."""
    lines = [f"{form}: {len(rows):,} filings"]
    for code in REQUIRED_ITEMS[form]:
        found = sum(row.statuses[code] == "found" for row in rows)
        lines.append(
            f"  Item {code} found: {found:,} of {len(rows):,} ({percent(found, len(rows))})"
        )
    covered = sum(is_covered(row) for row in rows)
    lines.append(
        f"  covered (every required Item found): {covered:,} of {len(rows):,} "
        f"({percent(covered, len(rows))})"
    )
    kept = [row for row in rows if not is_by_reference(row)]
    covered_kept = sum(is_covered(row) for row in kept)
    lines.append(
        f"  without the {len(rows) - len(kept)} by-reference filings: {covered_kept:,} of "
        f"{len(kept):,} ({percent(covered_kept, len(kept))})"
    )
    lines += misses_by_company(rows)
    lines += outliers(rows)
    lines += length_outliers(rows)
    return "\n".join(lines)


def misses_by_company(rows: list[Measured]) -> list[str]:
    """For each company with a miss: how many filings, and each Item's non-found statuses."""
    filings: Counter[str] = Counter(row.ticker for row in rows)
    misses: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        for code, status in row.statuses.items():
            if status != "found":
                misses[row.ticker][f"{code} {status}"] += 1
    if not misses:
        return ["  misses: none"]
    lines = ["  misses by company (filings of that company; Item and status: count):"]
    for ticker in sorted(misses, key=lambda t: (-sum(misses[t].values()), t)):
        detail = ", ".join(f"{key} {count}" for key, count in sorted(misses[ticker].items()))
        lines.append(f"    {ticker:6} ({filings[ticker]}) {detail}")
    return lines


def outliers(rows: list[Measured]) -> list[str]:
    """Filings with a section over LARGEST_SHARE of the document, and with Item order broken."""
    large = [row for row in rows if row.largest is not None]
    broken = [row for row in rows if row.order_broken]
    by_item = Counter(row.largest[0] for row in large if row.largest is not None)
    header = f"  sections over {LARGEST_SHARE:.0%} of their document: {len(large)}"
    if by_item:
        header += " (by Item: " + ", ".join(f"{c} {n}" for c, n in sorted(by_item.items())) + ")"
    lines = [header]
    for row in large:
        assert row.largest is not None
        code, share = row.largest
        lines.append(f"    {row.ticker:6} {row.filed} {row.accession}  Item {code} {share:.0%}")
    lines.append(f"  filings with Item order broken: {len(broken)}")
    lines += [f"    {row.ticker:6} {row.filed} {row.accession}" for row in broken]
    return lines


def length_outliers(rows: list[Measured]) -> list[str]:
    """Sections under half or over twice their company's median for the same Item.

    `rows` are one form's filings, so the median is per company, Item and form. A company with
    fewer than MEDIAN_MIN_FILINGS sections for an Item has no median to compare with.
    """
    by_item: dict[tuple[str, str], list[tuple[Measured, int]]] = defaultdict(list)
    for row in rows:
        for code, length in row.lengths.items():
            by_item[(row.ticker, code)].append((row, length))
    flagged = []
    for (ticker, code), entries in sorted(by_item.items()):
        if len(entries) < MEDIAN_MIN_FILINGS:
            continue
        middle = median(length for _, length in entries)
        for row, length in entries:
            if not MEDIAN_LOW * middle <= length <= MEDIAN_HIGH * middle:
                flagged.append(
                    f"    {ticker:6} {row.filed} {row.accession}  Item {code} {length:,} "
                    f"characters, company median {middle:,.0f}"
                )
    header = f"  sections under half or over twice their company's median: {len(flagged)}"
    return [header, *flagged]


def run(forms: tuple[str, ...], workers: int, limit: int | None) -> int:
    sys.path.insert(0, str(ROOT / "scripts"))
    from heading_scan import load_filings  # the same loader as the heading scan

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
            rows = pool.map(measure, filings, chunksize=4)
        sys.stdout.write(report(form, rows) + "\n\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Item parser over every downloaded filing."
    )
    parser.add_argument("--form", choices=FORMS, help="one form (default both)")
    parser.add_argument("--workers", type=int, default=4, help="processes (default 4)")
    parser.add_argument("--limit", type=int, help="only the first N filings of each form")
    args = parser.parse_args(argv)
    return run((args.form,) if args.form else FORMS, args.workers, args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
