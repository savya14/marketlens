"""Find stock splits in the stored facts and check them against config/splits.yaml (spec 6.11).

A hand-run check, not part of the test suite:

    uv run python scripts/detect_splits.py

When a company splits, the filings after the split print earlier periods again at the new basis:
EPS and dividends per share fall by the ratio, share counts rise by it. So for every period that
several filings print, two consecutive filings whose values differ by a split ratio are a split
restatement, and a split is many of them from one date on. The script lists the splits it finds
(both directions: a reverse split is a ratio below 1) and compares them with the table:

- a detected split the table lacks, or a table entry nothing supports, is a disagreement;
- an entry whose ex-date is not between the last filing at the old basis and the first at the new
  one is a disagreement too, because the factor is keyed on filing dates.

Exit code 1 if there is any disagreement. Cross-check the ex-dates against an independent list
(for example `uv run --with yfinance`) before editing the table.
"""

import asyncio
import sys
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.core.config import get_settings  # noqa: E402
from marketlens.ingestion.metrics import (  # noqa: E402
    PER_SHARE_CONCEPTS,
    SHARE_COUNT_CONCEPTS,
    Detected,
    Filed,
    SplitTable,
    compare,
    detect,
    load_splits,
)


def report(detected: Sequence[Detected], table: SplitTable) -> str:
    """The detected splits, the table's count and every disagreement."""
    lines = [f"{len(detected)} splits in the facts, {len(table.splits)} in the table"]
    for d in detected:
        lines.append(
            f"  {d.ticker:6} {d.multiplier:>7g}x  "
            f"{d.events:>3} restated periods  old basis to {d.last_old}  "
            f"new basis from {d.first_new} ({d.first_new_accession})"
        )
    problems = compare(detected, table)
    lines.extend(f"DISAGREES: {p}" for p in problems)
    lines.append(f"{len(problems)} disagreements")
    return "\n".join(lines)


async def _periods() -> dict[tuple[str, str, date | None, date], list[Filed]]:
    from sqlalchemy import select

    from marketlens.db.models import Company, FinancialFact
    from marketlens.db.session import create_engine

    concepts = [*PER_SHARE_CONCEPTS, *SHARE_COUNT_CONCEPTS]
    engine = create_engine(str(get_settings().database_url))
    periods: dict[tuple[str, str, date | None, date], list[Filed]] = defaultdict(list)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                select(
                    Company.ticker,
                    FinancialFact.concept,
                    FinancialFact.period_start,
                    FinancialFact.period_end,
                    FinancialFact.filed_on,
                    FinancialFact.value,
                    FinancialFact.accession_no,
                )
                .join(Company, Company.id == FinancialFact.company_id)
                .where(
                    Company.in_universe,
                    FinancialFact.taxonomy == "us-gaap",
                    FinancialFact.concept.in_(concepts),
                    FinancialFact.unit.in_(("USD/shares", "shares")),
                )
            )
            for ticker, concept, start, end, filed, value, accession in result:
                periods[(ticker, concept, start, end)].append((filed, float(value), accession))
    finally:
        await engine.dispose()
    return periods


def main() -> int:
    table = load_splits(get_settings().splits_file)
    detected = detect(asyncio.run(_periods()))
    sys.stdout.write(report(detected, table) + "\n")
    return 1 if compare(detected, table) else 0


if __name__ == "__main__":
    raise SystemExit(main())
