"""Print where the Item parser cut one Item of any downloaded filing, for reading a result.

A hand-run reading aid, like scripts/show_boundary.py, but for the parser's output on any filing
in data/raw rather than for a label on a fixture. It finds the filing by its accession number in
the filings table (so it needs `make up`), runs `parse_items` on the stored document, and prints
the section's offsets, length, share of the document and title, with `--width` characters either
side of its start and of its end. For an Item that is not found it prints the status and, where
the parser had a candidate, the warning's offsets with the same context.

    uv run python scripts/show_section.py 0001562762-21-000193 I.2
    uv run python scripts/show_section.py 0000732712-19-000012 1 --width 600

Offsets are 0-based indexes into `visible_text` of the document, the boundary is marked <<HERE>>.
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from show_boundary import DEFAULT_WIDTH, render_boundary  # noqa: E402

from marketlens.ingestion.parsers.items import parse_items  # noqa: E402
from marketlens.ingestion.parsers.models import ITEM_CODES, ParseResult  # noqa: E402
from marketlens.ingestion.parsers.text import visible_text  # noqa: E402


@dataclass(frozen=True)
class StoredFiling:
    ticker: str
    form: str
    filed: str
    accession: str
    path: Path


def describe(filing: StoredFiling, code: str, result: ParseResult, text: str, width: int) -> str:
    """The report for one Item of one parsed filing."""
    header = f"{filing.ticker} {filing.form} filed {filing.filed} {filing.accession}  Item {code}"
    item = next(item for item in result.items if item.item_code == code)
    if item.section is None:
        lines = [f"{header}  {item.status}"]
        for warning in result.warnings:
            if warning.item_code not in (code, None):
                continue
            lines.append(f"warning {warning.code}, offsets {warning.char_start}:{warning.char_end}")
            if warning.char_start is not None and warning.char_end is not None:
                lines.append(f"\nCANDIDATE START at {warning.char_start}")
                lines.append(render_boundary(text, warning.char_start, width))
                lines.append(f"\nCANDIDATE END at {warning.char_end}")
                lines.append(render_boundary(text, warning.char_end, width))
        return "\n".join(lines) + "\n"
    section = item.section
    share = section.char_count / len(text) if text else 0.0
    start = render_boundary(text, section.char_start, width)
    end = render_boundary(text, section.char_end, width)
    return (
        f"{header}  found via {section.parse_method}, {section.char_count} characters "
        f"({share:.0%} of {len(text)})\ntitle: {section.title}\n"
        f"\nSTART at offset {section.char_start}\n{start}\n"
        f"\nEND at offset {section.char_end}\n{end}\n"
    )


async def load_filing(accession: str, raw_dir: Path) -> StoredFiling | None:
    """The downloaded filing with this accession number, or None."""
    from sqlalchemy import select

    from marketlens.core.config import get_settings
    from marketlens.db.models.company import Company
    from marketlens.db.models.filing import Filing
    from marketlens.db.session import create_engine, create_session_factory

    engine = create_engine(str(get_settings().database_url))
    try:
        query = (
            select(
                Company.ticker,
                Filing.form_type,
                Filing.filing_date,
                Filing.accession_no,
                Filing.raw_path,
            )
            .join(Company, Company.id == Filing.company_id)
            .where(Filing.accession_no == accession, Filing.raw_path.is_not(None))
        )
        async with create_session_factory(engine)() as session:
            row = (await session.execute(query)).first()
    finally:
        await engine.dispose()
    if row is None:
        return None
    ticker, form, filed, number, raw_path = row
    return StoredFiling(ticker, form, filed.isoformat(), number, raw_dir / str(raw_path))


def run(accession: str, item: str, width: int) -> int:
    from marketlens.core.config import get_settings

    filing = asyncio.run(load_filing(accession, get_settings().raw_data_dir))
    if filing is None or not filing.path.is_file():
        sys.stderr.write(f"error: no downloaded filing with accession number {accession}\n")
        return 2
    code = item.upper()
    if code not in ITEM_CODES.get(filing.form, ()):
        sys.stderr.write(
            f"error: {accession} is a {filing.form}; its Items are {ITEM_CODES.get(filing.form)}\n"
        )
        return 2
    document = filing.path.read_bytes()
    result = parse_items(document, filing.form)
    sys.stdout.write(describe(filing, code, result, visible_text(document), width))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show where the parser cut one Item of a filing.")
    parser.add_argument("accession", help="accession number, for example 0001562762-21-000193")
    parser.add_argument("item", help="Item code: 1, 1A, 7, 7A, 8, I.2 or II.1A")
    parser.add_argument(
        "--width", type=int, default=DEFAULT_WIDTH, help="characters either side (default 300)"
    )
    args = parser.parse_args(argv)
    return run(args.accession, args.item, args.width)


if __name__ == "__main__":
    raise SystemExit(main())
