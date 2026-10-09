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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.core.config import get_settings  # noqa: E402
from marketlens.ingestion.metrics import SplitTable, load_splits  # noqa: E402

PER_SHARE_CONCEPTS = (
    "EarningsPerShareDiluted",
    "EarningsPerShareBasic",
    "CommonStockDividendsPerShareDeclared",
    "CommonStockDividendsPerShareCashPaid",
)
SHARE_COUNT_CONCEPTS = (
    "WeightedAverageNumberOfDilutedSharesOutstanding",
    "WeightedAverageNumberOfSharesOutstandingBasic",
    "CommonStockSharesOutstanding",
)
RATIOS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50)
MATCH_TOLERANCE = 0.03  # a ratio within 3% of a split ratio, to allow for rounding
MIN_CHANGE = 0.03  # values that differ by less are the same figure rounded
MIN_EVENTS = 3  # a split is restated by many periods; fewer is noise
CLUSTER_GAP_DAYS = 400  # restatements of one split are within a year; farther apart are two splits

Filed = tuple[date, float, str]  # filed_on, value, accession_no


@dataclass(frozen=True)
class Detected:
    """A split found in the facts: shares per old share, and the filings around it."""

    ticker: str
    multiplier: float
    events: int
    last_old: date  # the latest filing that printed a restated period at the old basis
    first_new: date  # the earliest filing that printed it at the new basis
    first_new_accession: str
    concepts: tuple[str, ...] = field(default=())


def split_multiplier(ratio: float, is_share_count: bool) -> float | None:
    """The share multiplier a ratio between two filings' values stands for, or None.

    A share count rises by the multiplier; a per-share figure falls by it. The multiplier must
    be close to one of `RATIOS` or its inverse (a reverse split).
    """
    multiplier = ratio if is_share_count else 1 / ratio
    for k in RATIOS:
        if abs(multiplier / k - 1) < MATCH_TOLERANCE:
            return float(k)
        if abs(multiplier * k - 1) < MATCH_TOLERANCE:
            return 1 / k
    return None


def restatement_events(
    periods: Mapping[tuple[str, str, date | None, date], Sequence[Filed]],
) -> dict[tuple[str, float], list[tuple[date, date, str, str]]]:
    """Split-sized changes between consecutive filings of one period.

    `periods` maps (ticker, concept, period start, period end) to the filings that print it. The
    result maps (ticker, multiplier) to (old filed, new filed, accession of the new, concept).
    """
    found: dict[tuple[str, float], list[tuple[date, date, str, str]]] = defaultdict(list)
    for (ticker, concept, _, _), filings in periods.items():
        ordered = sorted(filings)
        for old, new in pairwise(ordered):
            if not old[1] or not new[1] or abs(new[1] / old[1] - 1) <= MIN_CHANGE:
                continue
            multiplier = split_multiplier(new[1] / old[1], concept in SHARE_COUNT_CONCEPTS)
            if multiplier is not None:
                found[(ticker, multiplier)].append((old[0], new[0], new[2], concept))
    return found


def detect(periods: Mapping[tuple[str, str, date | None, date], Sequence[Filed]]) -> list[Detected]:
    """The splits the facts show: events of one ratio, grouped by the date they appear from."""
    splits = []
    for (ticker, multiplier), events in sorted(restatement_events(periods).items()):
        events.sort(key=lambda e: e[1])
        clusters = [[events[0]]]
        for event in events[1:]:
            if (event[1] - clusters[-1][-1][1]).days > CLUSTER_GAP_DAYS:
                clusters.append([])
            clusters[-1].append(event)
        for cluster in clusters:
            if len(cluster) >= MIN_EVENTS:
                first = min(cluster, key=lambda e: e[1])
                splits.append(
                    Detected(
                        ticker,
                        multiplier,
                        len(cluster),
                        max(e[0] for e in cluster),
                        first[1],
                        first[2],
                        tuple(sorted({e[3] for e in cluster})),
                    )
                )
    return sorted(splits, key=lambda s: (s.ticker, s.first_new))


def compare(detected: Sequence[Detected], table: SplitTable) -> list[str]:
    """The disagreements between the detected splits and the table, one line each."""
    problems = []
    listed = {(s.ticker, float(s.multiplier)): s for s in table.splits}
    for found in detected:
        entry = next(
            (
                s
                for (t, m), s in listed.items()
                if t == found.ticker
                and abs(m / found.multiplier - 1) < 1e-9
                and found.last_old < s.ex_date <= found.first_new
            ),
            None,
        )
        if entry is None:
            problems.append(
                f"{found.ticker} {found.multiplier:g}x: found in the facts "
                f"(old basis to {found.last_old}, new from {found.first_new}), not in the table"
            )
    for entry in table.splits:
        support = [
            f
            for f in detected
            if f.ticker == entry.ticker and abs(float(entry.multiplier) / f.multiplier - 1) < 1e-9
        ]
        if not support:
            problems.append(
                f"{entry.ticker} {entry.ratio} {entry.ex_date}: no support in the facts"
            )
        elif not any(f.last_old < entry.ex_date <= f.first_new for f in support):
            problems.append(
                f"{entry.ticker} {entry.ratio}: ex-date {entry.ex_date} is not between the last "
                f"filing at the old basis ({support[0].last_old}) and the first at the new "
                f"({support[0].first_new})"
            )
    return problems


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
