"""The sum and balance checks on `metrics_resolved` (spec xbrl-facts.md 11).

A hand-run check, not part of the test suite:

    uv run python scripts/check_invariants.py

For a flow metric whose quarters add up (not per-share averages), Q1 + Q2 + Q3 + Q4 must equal the
fiscal year, within rounding. It is checked twice: only for company-years where all four quarters
are reported by a filing (none derived: the real test of the resolver), and for every company-year
that has the four, derived ones included. A balance-sheet figure has no sum; its fourth quarter is
the year-end balance, so there must be no stored Q4 row for it and the API serves the FY as Q4.

Lists every failure by company-year. Exit code 1 if there is one, which the backfill's recasts
(GE, Morgan Stanley, Marathon Petroleum) make normal today: they are in docs/STATUS.md.
"""

import asyncio
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.core.config import get_settings  # noqa: E402
from marketlens.ingestion.metrics import ConceptMap, load_concept_map  # noqa: E402

PER_SHARE_TOLERANCE = Decimal("0.05")  # dollars per share
RELATIVE_TOLERANCE = Decimal("0.0005")  # of the year
ABSOLUTE_TOLERANCE = Decimal(3_000_000)  # plus a few million for companies that round to millions
QUARTERS = ("Q1", "Q2", "Q3", "Q4")

Row = tuple[str, str, int, str, Decimal, str]  # ticker, metric, year, period, value, derivation
Failure = tuple[str, str, int, Decimal, Decimal]  # ticker, metric, year, quarters minus year, year


def tolerance(unit: str, year_value: Decimal) -> Decimal:
    """How far four quarters may be from the year before it is a failure."""
    if unit == "USD/shares":
        return PER_SHARE_TOLERANCE
    return RELATIVE_TOLERANCE * abs(year_value) + ABSOLUTE_TOLERANCE


def sum_failures(
    rows: Sequence[Row], concept_map: ConceptMap, only_reported: bool
) -> tuple[int, list[Failure]]:
    """(company-years checked, failures) of Q1+Q2+Q3+Q4 = FY for additive flow metrics."""
    additive = {
        m: spec.unit
        for m, spec in concept_map.metrics.items()
        if spec.kind == "flow" and spec.additive
    }
    by_year: dict[tuple[str, str, int], dict[str, tuple[Decimal, str]]] = defaultdict(dict)
    for ticker, metric, year, period, value, derivation in rows:
        if metric in additive:
            by_year[(ticker, metric, year)][period] = (value, derivation)
    checked = 0
    failures: list[Failure] = []
    for (ticker, metric, year), periods in sorted(by_year.items()):
        if not all(p in periods for p in (*QUARTERS, "FY")):
            continue
        if only_reported and any(periods[q][1] != "reported" for q in QUARTERS):
            continue
        checked += 1
        difference = sum(periods[q][0] for q in QUARTERS) - periods["FY"][0]
        if abs(difference) > tolerance(additive[metric], periods["FY"][0]):
            failures.append((ticker, metric, year, difference, periods["FY"][0]))
    return checked, failures


def stock_fourth_quarters(rows: Sequence[Row], concept_map: ConceptMap) -> int:
    """Stored Q4 rows of balance-sheet metrics; the year-end balance is the FY row, so none."""
    stocks = {m for m, spec in concept_map.metrics.items() if spec.kind == "stock"}
    return sum(1 for r in rows if r[1] in stocks and r[3] == "Q4")


def format_failure(failure: Failure) -> str:
    ticker, metric, year, difference, year_value = failure
    if abs(year_value) < 1000:  # a per-share figure
        return (
            f"  {ticker:6} {metric:20} fiscal {year}: quarters minus year "
            f"{difference:+.4f} (year {year_value:.4f})"
        )
    return (
        f"  {ticker:6} {metric:20} fiscal {year}: quarters minus year "
        f"{difference / 10**6:+,.1f} M ({difference / year_value:+.1%} of the year)"
    )


def report(rows: Sequence[Row], concept_map: ConceptMap) -> str:
    """Both sum checks with every failure listed, and the balance-sheet check."""
    lines = []
    for title, only_reported in (
        ("all four quarters reported (none derived)", True),
        ("every company-year with four quarters, derived ones included", False),
    ):
        checked, failures = sum_failures(rows, concept_map, only_reported)
        by_company = Counter(f[0] for f in failures).most_common()
        lines.append(f"{title}: {checked} company-years checked, {len(failures)} fail")
        if by_company:
            lines.append("  by company: " + ", ".join(f"{t} {n}" for t, n in by_company))
        lines.extend(format_failure(f) for f in failures)
    lines.append(
        f"balance-sheet metrics with a stored Q4 row: {stock_fourth_quarters(rows, concept_map)}"
    )
    return "\n".join(lines)


async def _rows() -> list[Row]:
    from sqlalchemy import select

    from marketlens.db.models import Company, MetricResolved
    from marketlens.db.session import create_engine

    engine = create_engine(str(get_settings().database_url))
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                select(
                    Company.ticker,
                    MetricResolved.metric,
                    MetricResolved.fiscal_year,
                    MetricResolved.fiscal_period,
                    MetricResolved.value,
                    MetricResolved.derivation,
                )
                .join(Company, Company.id == MetricResolved.company_id)
                .where(Company.in_universe)
            )
            return [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in result]
    finally:
        await engine.dispose()


def main() -> int:
    concept_map = load_concept_map(get_settings().concept_map_file)
    rows = asyncio.run(_rows())
    sys.stdout.write(report(rows, concept_map) + "\n")
    failed = sum(len(sum_failures(rows, concept_map, only)[1]) for only in (True, False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
