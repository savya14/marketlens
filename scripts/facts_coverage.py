"""Coverage of the 18 metrics across the universe (spec xbrl-facts.md 5.2, 5.3 and 11).

A hand-run measurement, not part of the test suite. Two views of the same question, which metrics
exist for which companies:

    uv run python scripts/facts_coverage.py --cache   # concept presence, from the cached payloads
    uv run python scripts/facts_coverage.py           # resolved rows, from metrics_resolved

`--cache` reads `companyfacts` payloads already in RAW_DATA_DIR/_json/companyfacts (fetched by the
facts task or the admin ingest) and the concept map: for each metric, how many companies have a
value under any of their candidate concepts since 2020, which concept supplies each, and who has
none. It needs the database only for the list of companies. The default view reads
`metrics_resolved`: per metric, the companies and fiscal years that resolved, and the FY series
that jump by more than the continuity threshold (spec 5.3).
"""

import argparse
import asyncio
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from datetime import date
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marketlens.core.config import get_settings  # noqa: E402
from marketlens.ingestion.metrics import ConceptMap, load_concept_map  # noqa: E402
from marketlens.ingestion.xbrl import Fact, flatten_company_facts  # noqa: E402

SINCE = date(2020, 1, 1)  # the PRD covers fiscal 2020 onward
JUMP_THRESHOLD = (
    0.60  # an annual figure that moves by more than this is listed (spec 5.3, a first guess)
)
CONTINUITY_METRICS = ("revenue", "net_income")
PERIOD_ORDER = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "FY": 5}


def presence(
    facts: Sequence[Fact], concepts: Sequence[str], unit: str, since: date = SINCE
) -> dict[str, int]:
    """For each candidate concept, how many facts in `unit` end on or after `since`."""
    wanted = {concept: 0 for concept in concepts}
    for fact in facts:
        key = f"{fact.taxonomy}:{fact.concept}"
        if key in wanted and fact.unit == unit and fact.period_end >= since:
            wanted[key] += 1
    return {concept: count for concept, count in wanted.items() if count}


def cache_report(concept_map: ConceptMap, facts_by_ticker: Mapping[str, Sequence[Fact]]) -> str:
    """Per metric: companies with a value, the concept that supplies each, and those with none."""
    lines = [f"{len(facts_by_ticker)} companies, facts ending on or after {SINCE}"]
    for metric, spec in concept_map.metrics.items():
        supplied: Counter[str] = Counter()
        missing: list[str] = []
        for ticker, facts in sorted(facts_by_ticker.items()):
            found = presence(facts, concept_map.concepts_for(metric, ticker), spec.unit)
            if found:
                # The first candidate with data is the one that wins on its own periods.
                supplied[next(iter(found))] += 1
            else:
                missing.append(ticker)
        have = len(facts_by_ticker) - len(missing)
        lines.append(
            f"{metric:22} {have:>2}/{len(facts_by_ticker)}  {dict(supplied.most_common())}"
        )
        if missing:
            lines.append(f"{'':22} none: {', '.join(missing)}")
    return "\n".join(lines)


def jumps(
    series: Mapping[int, float], threshold: float = JUMP_THRESHOLD
) -> list[tuple[int, float]]:
    """The fiscal years whose value moved by more than `threshold` from the year before."""
    found = []
    for year in sorted(series):
        before = series.get(year - 1)
        if before:
            change = (series[year] - before) / abs(before)
            if abs(change) > threshold:
                found.append((year, change))
    return found


def resolved_report(
    rows: Sequence[tuple[str, str, int, str, str]], tickers: Sequence[str], metrics: Sequence[str]
) -> str:
    """Coverage of `metrics_resolved`; `rows` are (ticker, metric, year, period, derivation)."""
    by_metric: dict[str, dict[str, set[tuple[int, str]]]] = defaultdict(lambda: defaultdict(set))
    derived: Counter[str] = Counter()
    for ticker, metric, year, period, derivation in rows:
        by_metric[metric][ticker].add((year, period))
        if derivation != "reported":
            derived[metric] += 1
    lines = [f"{len(tickers)} companies"]
    for metric in metrics:
        companies = by_metric[metric]
        annual = [sum(1 for _, p in periods if p == "FY") for periods in companies.values()]
        lines.append(
            f"{metric:22} {len(companies):>2}/{len(tickers)} companies, "
            f"{sum(len(p) for p in companies.values()):>4} rows, "
            f"{sum(annual):>3} FY rows, {derived[metric]:>3} derived"
        )
        missing = [t for t in tickers if t not in companies]
        if missing:
            lines.append(f"{'':22} none: {', '.join(missing)}")
    return "\n".join(lines)


def continuity_report(series: Mapping[tuple[str, str], Mapping[int, float]]) -> str:
    """Annual series that move by more than the threshold in a year, to be read (spec 5.3)."""
    lines = [
        f"annual {', '.join(CONTINUITY_METRICS)} moving more than {JUMP_THRESHOLD:.0%} in a year"
    ]
    found = 0
    for (ticker, metric), values in sorted(series.items()):
        for year, change in jumps(values):
            found += 1
            lines.append(f"  {ticker:6} {metric:11} fiscal {year}: {change:+.0%}")
    lines.append(f"{found} to read")
    return "\n".join(lines)


def definition_switches(
    rows: Sequence[tuple[str, str, int, str, str]], metrics: Collection[str]
) -> list[tuple[str, str, int, str, str, str]]:
    """Where a company's series changes concept: (ticker, metric, year, period, from, to).

    `rows` are (ticker, metric, year, period, source_concept). Only the `metrics` named are
    looked at: those that take one concept per company, which must never switch (spec 6.6). A
    flow's fiscal year also has its Q4 and FY from one concept, so periods are read in order.
    """
    series: dict[tuple[str, str], list[tuple[int, int, str, str]]] = defaultdict(list)
    for ticker, metric, year, period, concept in rows:
        if metric in metrics:
            series[(ticker, metric)].append((year, PERIOD_ORDER[period], period, concept))
    found = []
    for (ticker, metric), points in sorted(series.items()):
        points.sort()
        for before, after in pairwise(points):
            if before[3] != after[3]:
                found.append((ticker, metric, after[0], after[2], before[3], after[3]))
    return found


def definition_report(
    rows: Sequence[tuple[str, str, int, str, str]], concept_map: ConceptMap
) -> str:
    """The mid-series definition switches of the metrics that must have none."""
    metrics = [m for m, spec in concept_map.metrics.items() if spec.choice == "company"]
    found = definition_switches(rows, metrics)
    lines = [f"mid-series definition switches in {', '.join(metrics)}"]
    for ticker, metric, year, period, before, after in found:
        lines.append(f"  {ticker:6} {metric:20} fiscal {year} {period}: {before} -> {after}")
    lines.append(f"{len(found)} switches")
    return "\n".join(lines)


def shares_report(rows: Sequence[tuple[str, str, date, date]], tickers: Sequence[str]) -> str:
    """Shares outstanding per company: rows, source concept and the date the counts refer to.

    `rows` are (ticker, source_concept, period end of the row, date of its source fact). A cover
    count (`dei`) is as of the cover date, weeks after the period end; the report shows the lag.
    """
    by_company: dict[str, list[tuple[str, date, date]]] = defaultdict(list)
    for ticker, concept, period_end, as_of in rows:
        by_company[ticker].append((concept, period_end, as_of))
    lines = [f"shares_outstanding: {len(by_company)} of {len(tickers)} companies have a series"]
    for ticker in tickers:
        found = by_company.get(ticker)
        if not found:
            lines.append(f"  {ticker:6} none")
            continue
        lags = sorted((as_of - period_end).days for _, period_end, as_of in found)
        concept = Counter(c for c, _, _ in found).most_common(1)[0][0]
        lines.append(
            f"  {ticker:6} {len(found):>3} rows  {concept.split(':')[0]:7} "
            f"as-of lag median {lags[len(lags) // 2]:>3} d, max {lags[-1]:>3} d"
        )
    return "\n".join(lines)


async def _universe() -> list[tuple[str, str]]:
    from sqlalchemy import text

    from marketlens.db.session import create_engine

    engine = create_engine(str(get_settings().database_url))
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("select ticker, cik from companies where in_universe order by ticker")
            )
            return [(row[0], row[1]) for row in result]
    finally:
        await engine.dispose()


def _cached_facts(universe: Sequence[tuple[str, str]]) -> dict[str, list[Fact]]:
    directory = get_settings().raw_data_dir / "_json" / "companyfacts"
    facts: dict[str, list[Fact]] = {}
    for ticker, cik in universe:
        path = directory / f"CIK{cik}.json"
        if path.exists():
            payload = json.loads(path.read_text())
            facts[ticker] = flatten_company_facts(payload, ended_on_or_after=SINCE).facts
    return facts


async def _resolved() -> tuple[
    list[tuple[str, str, int, str, str]],
    list[str],
    dict[tuple[str, str], dict[int, float]],
    list[tuple[str, str, int, str, str]],
    list[tuple[str, str, date, date]],
]:
    from sqlalchemy import select

    from marketlens.db.models import Company, FinancialFact, MetricResolved
    from marketlens.db.session import create_engine, create_session_factory

    engine = create_engine(str(get_settings().database_url))
    try:
        async with create_session_factory(engine)() as session:
            result = await session.execute(
                select(
                    Company.ticker,
                    MetricResolved.metric,
                    MetricResolved.fiscal_year,
                    MetricResolved.fiscal_period,
                    MetricResolved.derivation,
                    MetricResolved.value,
                    MetricResolved.source_concept,
                )
                .join(Company, Company.id == MetricResolved.company_id)
                .where(Company.in_universe)
            )
            found = list(result)
            counted = await session.execute(
                select(
                    Company.ticker,
                    MetricResolved.source_concept,
                    MetricResolved.period_end,
                    FinancialFact.period_end,
                )
                .join(Company, Company.id == MetricResolved.company_id)
                .join(FinancialFact, FinancialFact.id == MetricResolved.source_fact_ids[1])
                .where(Company.in_universe, MetricResolved.metric == "shares_outstanding")
            )
            shares = [(r[0], r[1], r[2], r[3]) for r in counted]
            tickers = list(
                (await session.scalars(select(Company.ticker).where(Company.in_universe))).all()
            )
    finally:
        await engine.dispose()
    rows = [(r[0], r[1], r[2], r[3], r[4]) for r in found]
    series: dict[tuple[str, str], dict[int, float]] = defaultdict(dict)
    for ticker, metric, year, period, _, value, _ in found:
        if period == "FY" and metric in CONTINUITY_METRICS:
            series[(ticker, metric)][year] = float(value)
    concepts = [(r[0], r[1], r[2], r[3], r[6]) for r in found]
    return rows, sorted(tickers), series, concepts, shares


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--cache", action="store_true", help="read the cached payloads, not metrics_resolved"
    )
    args = parser.parse_args()
    concept_map = load_concept_map(get_settings().concept_map_file)
    if args.cache:
        facts = _cached_facts(asyncio.run(_universe()))
        sys.stdout.write(cache_report(concept_map, facts) + "\n")
    else:
        rows, tickers, series, concepts, shares = asyncio.run(_resolved())
        sys.stdout.write(resolved_report(rows, tickers, list(concept_map.metrics)) + "\n\n")
        sys.stdout.write(continuity_report(series) + "\n\n")
        sys.stdout.write(definition_report(concepts, concept_map) + "\n\n")
        sys.stdout.write(shares_report(shares, tickers) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
