"""The sum and balance checks on `metrics_resolved` (spec xbrl-facts.md 11).

A hand-run check, not part of the test suite:

    uv run python scripts/check_invariants.py

A third check looks for figures printed rounded to 0.1 bn: a dollar series with three or more
values that are exact multiples of 100 M is listed, with the verdict of whoever read it.

For a flow metric whose quarters add up (not per-share averages), Q1 + Q2 + Q3 + Q4 must equal the
fiscal year, within rounding. It is checked twice: only for company-years where all four quarters
are reported by a filing (none derived: the real test of the resolver), and for every company-year
that has the four, derived ones included. A balance-sheet figure has no sum; its fourth quarter is
the year-end balance, so there must be no stored Q4 row for it and the API serves the FY as Q4.

A fourth check looks for share counts filed in thousands or millions: a count a hundred times or
more away from net income / diluted EPS, or from the middle value of the company's own counts.

Lists every failure by company-year. Exit code 1 if there is one, which the years that a company
restated only in part (GE, Morgan Stanley) make normal today: `mixed_basis` marks them.
"""

import asyncio
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.core.config import get_settings  # noqa: E402
from marketlens.ingestion.metrics import ConceptMap, load_concept_map  # noqa: E402

PER_SHARE_TOLERANCE = Decimal("0.05")  # dollars per share
RELATIVE_TOLERANCE = Decimal("0.0005")  # of the year
ABSOLUTE_TOLERANCE = Decimal(3_000_000)  # plus a few million for companies that round to millions
ROUND_MULTIPLE = Decimal(100_000_000)  # a figure printed rounded to 0.1 bn is a multiple of this
ROUND_MINIMUM = 3  # a series with this many such values is read (a single one is a coincidence)
WRONG_SCALE = 100  # this many times too small or too large is thousands or millions, not business

# The flagged series that have been read, with the verdict (2026-10-09). A flagged series not in
# this table is new and makes the check fail until somebody reads it.
READ_ROUNDED = {
    ("PG", "rnd_expense"): (
        "rounded, known gap: every year of P&G's research and development is a multiple of "
        "100 M (1.9 bn, 1.8, 1.9, 2.0 ...); the facts carry no more exact figure"
    ),
    ("NVDA", "dividends_paid"): (
        "rounded at the source: the cumulative figures give 100 M for these quarters too; where "
        "they are more exact, the resolver takes their difference (spec 6.12)"
    ),
    ("META", "capex"): (
        "genuine: two fourth quarters are derived from exact cumulative figures (15,102 - 11,002 "
        "= 4,100; 18,690 - 13,290 = 5,400) and the first quarter of 2024 is 6,400 in both filings"
    ),
    ("VZ", "net_income"): (
        "genuine: each quarter equals the exact difference of its cumulative figures "
        "(8,856 - 4,156 = 4,700; 11,045 - 5,245 = 5,800; 14,679 - 9,779 = 4,900)"
    ),
}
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


def rounded_series(rows: Sequence[Row], concept_map: ConceptMap) -> list[tuple[str, str, int, int]]:
    """Dollar series with three or more values that are exact multiples of 100 M.

    A figure printed rounded to 0.1 bn (NEE's revenue, CSCO's dividends paid) is a wrong value
    that no sum check sees. Per-share values and share counts are skipped, and so are zeros.
    Returns (ticker, metric, rounded values, values) for each series.
    """
    dollars = {m for m, spec in concept_map.metrics.items() if spec.unit == "USD"}
    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for ticker, metric, _, _, value, _ in rows:
        if metric in dollars:
            counts[(ticker, metric)][1] += 1
            if value != 0 and value % ROUND_MULTIPLE == 0:
                counts[(ticker, metric)][0] += 1
    return [
        (ticker, metric, rounded, total)
        for (ticker, metric), (rounded, total) in sorted(counts.items())
        if rounded >= ROUND_MINIMUM
    ]


def unread_rounded(rows: Sequence[Row], concept_map: ConceptMap) -> list[tuple[str, str]]:
    """Flagged series that nobody has read (not in `READ_ROUNDED`)."""
    return [
        (t, m) for t, m, _, _ in rounded_series(rows, concept_map) if (t, m) not in READ_ROUNDED
    ]


def wrong_scales(rows: Sequence[Row], concept_map: ConceptMap) -> list[tuple[str, str, int, str]]:
    """Share counts that cannot be in shares: (ticker, metric, year, period), sorted.

    McDonald's 751.8 shares of 2021 were millions. Most of its counts were, so its own middle value
    would call the right ones wrong: net income / diluted EPS decides first, where there is one.
    """
    counts = {m for m, spec in concept_map.metrics.items() if spec.unit == "shares"}
    values = {(t, m, y, p): v for t, m, y, p, v, _ in rows}
    series: dict[tuple[str, str], list[Decimal]] = defaultdict(list)
    for (ticker, metric, _, _), value in values.items():
        if metric in counts:
            series[(ticker, metric)].append(value)
    wrong = []
    for (ticker, metric, year, period), value in values.items():
        if metric not in counts:
            continue
        income = values.get((ticker, "net_income", year, period))
        eps = values.get((ticker, "eps_diluted", year, period))
        about = abs(income / eps) if income and eps else median(series[(ticker, metric)])
        if value <= 0 or not 1 / Decimal(WRONG_SCALE) < about / value < WRONG_SCALE:
            wrong.append((ticker, metric, year, period))
    return sorted(wrong)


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
    flagged = rounded_series(rows, concept_map)
    lines.append(
        f"dollar series with {ROUND_MINIMUM}+ values that are multiples of 100 M: {len(flagged)}"
    )
    for ticker, metric, rounded, total in flagged:
        verdict = READ_ROUNDED.get((ticker, metric), "NEW: not read yet")
        lines.append(f"  {ticker:6} {metric:20} {rounded} of {total} values: {verdict}")
    lines.append(
        f"balance-sheet metrics with a stored Q4 row: {stock_fourth_quarters(rows, concept_map)}"
    )
    scales = wrong_scales(rows, concept_map)
    lines.append(f"share counts at the wrong scale: {len(scales)}")
    lines.extend(f"  {t:6} {m:20} fiscal {y} {p}" for t, m, y, p in scales)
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
    wrong = unread_rounded(rows, concept_map) or wrong_scales(rows, concept_map)
    return 1 if failed or wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
