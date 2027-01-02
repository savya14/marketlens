"""Resolved metrics: `financial_facts` rows in, one value per metric and fiscal period out.

Pure: no database, no network (spec xbrl-facts.md 2). This module holds the concept map (spec 5),
which says which concepts make up each metric, and, from step S5, the resolution rules of spec 6.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NamedTuple

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from marketlens.core.errors import MarketLensError
from marketlens.db.models.financial_fact import FACT_TAXONOMIES

if TYPE_CHECKING:  # xbrl.py imports this module; the cycle is for the type checker only
    from marketlens.ingestion.xbrl import Fact

RESOLVER_VERSION = "3"  # recorded on every metrics_resolved row; bump it when the output changes

_CONCEPT = re.compile(r"(?P<taxonomy>[a-z][a-z-]*):(?P<name>[A-Za-z][A-Za-z0-9]*)")


class ConceptMapError(MarketLensError):
    """config/concept_map.yaml is missing, not YAML, or breaks a rule of spec section 5."""


class MetricSpec(BaseModel):
    """One canonical metric: what it is, its unit, and its concepts in priority order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: str
    kind: Literal["flow", "stock"]
    unit: Literal["USD", "shares", "USD/shares"]
    additive: bool = True
    non_negative: bool = False  # a derived quarter below zero is refused (spec 6.7)
    # a year or year-to-date figure below the sum of the reported quarters inside it is refused
    cumulative_floor: bool = False
    choice: Literal["period", "company"] = "period"
    by: Literal["coverage", "order"] = "coverage"  # with choice: company, how the concept is chosen
    concepts: tuple[str, ...]

    @field_validator("concepts")
    @classmethod
    def _concepts_are_valid(cls, concepts: tuple[str, ...]) -> tuple[str, ...]:
        return validate_concepts(concepts)

    @model_validator(mode="after")
    def _by_belongs_to_a_company_choice(self) -> "MetricSpec":
        if self.choice == "period" and self.by != "coverage":
            raise ValueError("'by' only applies to choice: company")
        return self


class Override(BaseModel):
    """A company's change to a metric's concept list."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["replace", "prepend", "append"] = "replace"
    concepts: tuple[str, ...]

    @field_validator("concepts")
    @classmethod
    def _concepts_are_valid(cls, concepts: tuple[str, ...]) -> tuple[str, ...]:
        return validate_concepts(concepts)


class ConceptMap(BaseModel):
    """config/concept_map.yaml (spec 5): metrics and per-company overrides."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    metrics: Mapping[str, MetricSpec]
    overrides: Mapping[str, Mapping[str, Override]] = {}

    @model_validator(mode="after")
    def _overrides_name_known_metrics(self) -> "ConceptMap":
        for ticker, changes in self.overrides.items():
            unknown = sorted(set(changes) - set(self.metrics))
            if unknown:
                raise ValueError(f"overrides for {ticker} name unknown metrics {unknown}")
        return self

    def concepts_for(self, metric: str, ticker: str) -> tuple[str, ...]:
        """The concept list for one company: the shared list changed by its override, if any."""
        shared = self.metrics[metric].concepts
        override = self.overrides.get(ticker, {}).get(metric)
        if override is None:
            return shared
        if override.mode == "replace":
            combined = override.concepts
        elif override.mode == "prepend":
            combined = override.concepts + shared
        else:
            combined = shared + override.concepts
        return tuple(dict.fromkeys(combined))  # a concept named twice keeps its first place


def validate_concepts(concepts: tuple[str, ...]) -> tuple[str, ...]:
    """At least one `taxonomy:Name`, taxonomy one we keep, none twice (spec 5)."""
    if not concepts:
        raise ValueError("a metric needs at least one concept")
    for concept in concepts:
        match = _CONCEPT.fullmatch(concept)
        if match is None:
            raise ValueError(f"{concept!r} is not 'taxonomy:Concept'")
        if match["taxonomy"] not in FACT_TAXONOMIES:
            raise ValueError(f"{concept!r}: taxonomy must be one of {FACT_TAXONOMIES}")
    if len(set(concepts)) != len(concepts):
        raise ValueError("a concept is listed twice")
    return concepts


def load_concept_map(path: Path) -> ConceptMap:
    """Read and validate the concept map; any problem is a `ConceptMapError` naming the file."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConceptMapError(f"concept map not found: {path}") from exc
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConceptMapError(f"concept map is not valid YAML: {path}") from exc
    try:
        return ConceptMap.model_validate(document)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise ConceptMapError(f"{path}: {problems}") from exc


# --------------------------------------------------------------------------------------
# Stock splits (spec 6.11)
# --------------------------------------------------------------------------------------

_RATIO = re.compile(r"(?P<new>[1-9][0-9]*):(?P<old>[1-9][0-9]*)")
SHARE_COUNT_UNIT = "shares"
PER_SHARE_UNIT = "USD/shares"


class SplitsError(MarketLensError):
    """config/splits.yaml is missing, not YAML, or breaks a rule of spec section 6.11."""


class Split(BaseModel):
    """One stock split: the first trading day at the new basis and how many shares replaced one."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ticker: str
    ex_date: date
    ratio: str  # "new:old": "4:1" is a 4-for-1 split, "1:8" a 1-for-8 reverse split
    accession: str  # the first filing that prints prior periods at the new basis

    @field_validator("ratio")
    @classmethod
    def _ratio_is_two_positive_whole_numbers(cls, ratio: str) -> str:
        match = _RATIO.fullmatch(ratio)
        if match is None or match["new"] == match["old"]:
            raise ValueError(f"{ratio!r} is not 'new:old' with two different positive integers")
        return ratio

    @property
    def multiplier(self) -> Decimal:
        """How many shares one share became: 4 for "4:1", 0.125 for "1:8"."""
        match = _RATIO.fullmatch(self.ratio)
        assert match is not None  # checked when the split was built
        return Decimal(match["new"]) / Decimal(match["old"])


class SplitTable(BaseModel):
    """config/splits.yaml: every split of the universe since 2018."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    splits: tuple[Split, ...] = ()

    @model_validator(mode="after")
    def _one_split_per_company_and_day(self) -> "SplitTable":
        days = [(s.ticker, s.ex_date) for s in self.splits]
        if len(set(days)) != len(days):
            raise ValueError("a company has two splits on one day")
        return self

    def factor_after(self, ticker: str, filed_on: date) -> Decimal:
        """The product of the multipliers of the company's splits whose ex-date is after a filing.

        A figure printed by that filing is on the basis from before those splits; share counts
        times this factor and per-share figures divided by it are on today's basis. A filing made
        on or after an ex-date already prints the new basis, so that split does not count.
        """
        factor = Decimal(1)
        for split in self.splits:
            if split.ticker == ticker and split.ex_date > filed_on:
                factor *= split.multiplier
        return factor


def load_splits(path: Path) -> SplitTable:
    """Read and validate the split table; any problem is a `SplitsError` naming the file."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise SplitsError(f"split table not found: {path}") from exc
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SplitsError(f"split table is not valid YAML: {path}") from exc
    try:
        return SplitTable.model_validate(document)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise SplitsError(f"{path}: {problems}") from exc


def on_current_basis(value: Decimal, unit: str, factor: Decimal) -> Decimal:
    """A figure moved to today's share basis: share counts times the factor, per-share divided."""
    if unit == SHARE_COUNT_UNIT:
        return value * factor
    if unit == PER_SHARE_UNIT:
        return value / factor
    return value


# --------------------------------------------------------------------------------------
# Finding splits in the facts (spec 6.11)
# --------------------------------------------------------------------------------------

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
PeriodKey = tuple[str, str, date | None, date]  # ticker, concept, period start, period end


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
    periods: Mapping[PeriodKey, Sequence[Filed]],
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


def facts_periods(ticker: str, facts: Sequence["IdentifiedFact"]) -> dict[PeriodKey, list[Filed]]:
    """The per-share and share-count figures of one company, grouped by the period they are for."""
    periods: dict[PeriodKey, list[Filed]] = {}
    for stored in facts:
        fact = stored.fact
        counts = fact.concept in SHARE_COUNT_CONCEPTS and fact.unit == SHARE_COUNT_UNIT
        per_share = fact.concept in PER_SHARE_CONCEPTS and fact.unit == PER_SHARE_UNIT
        if fact.taxonomy == "us-gaap" and (counts or per_share):
            key = (ticker, fact.concept, fact.period_start, fact.period_end)
            periods.setdefault(key, []).append(
                (fact.filed_on, float(fact.value), fact.accession_no)
            )
    return periods


def detect(periods: Mapping[PeriodKey, Sequence[Filed]]) -> list[Detected]:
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


def unlisted_splits(detected: Sequence[Detected], table: SplitTable) -> list[Detected]:
    """The detected splits with no entry in the table: same company, same ratio, and an ex-date
    between the last filing at the old basis and the first at the new one."""
    return [
        found
        for found in detected
        if not any(
            s.ticker == found.ticker
            and abs(float(s.multiplier) / found.multiplier - 1) < 1e-9
            and found.last_old < s.ex_date <= found.first_new
            for s in table.splits
        )
    ]


def compare(detected: Sequence[Detected], table: SplitTable) -> list[str]:
    """The disagreements between the detected splits and the table, one line each."""
    problems = [
        f"{found.ticker} {found.multiplier:g}x: found in the facts "
        f"(old basis to {found.last_old}, new from {found.first_new}), not in the table"
        for found in unlisted_splits(detected, table)
    ]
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


# --------------------------------------------------------------------------------------
# Resolution (spec 6)
# --------------------------------------------------------------------------------------

RESTATED_TOLERANCE = Decimal("0.001")  # a revision of more than 0.1% is a restatement (6.5)
CONFLICT_TOLERANCE = Decimal("0.001")  # and the same for two sources of one period (6.7)
CONFLICT_ABSOLUTE = Decimal(1)  # plus one unit of rounding
ANNUAL_MIN_DAYS = 300  # a fiscal year is 49 to 53 weeks; this and the next find it among durations
ANNUAL_MAX_DAYS = 380
START_TOLERANCE_DAYS = 0  # measured: 844 of 844 starts are exact (6.2)
CUMULATIVE_TOLERANCE = Decimal("0.01")  # a year-to-date figure may be this far below its quarters
CUMULATIVE_ROUNDING = Decimal("0.005")  # plus half a cent for each quarter, printed to the cent
RECAST_TOLERANCE = Decimal("0.05")  # a derived quarter may be this much off from a recast (6.7)
SUM_RELATIVE = Decimal("0.0005")  # four quarters may be this far from their year (6.12)
SUM_ABSOLUTE = Decimal(3_000_000)  # plus a few million, for companies that round to millions
SUM_PER_SHARE = Decimal("0.02")  # half a cent for each of four quarters printed to the cent
ROUNDED_TO = Decimal(100_000_000)  # a quarter that is a multiple of this may be rounded (6.12)
QUARTERLY_RATE_YEARS = 2  # this many years that are one quarter's rate make the others doubtful
SCALE_TOLERANCE = Decimal("0.05")  # how near income / EPS must be to a rescaled count (6.13)
NEIGHBOUR_TOLERANCE = Decimal("0.25")  # and the count of the year beside it, without an EPS
SHARE_SCALES = (Decimal(1_000), Decimal(1_000_000))  # filed in thousands, or in millions

QUARTERS = ("Q1", "Q2", "Q3")
STOCK_PERIODS = ("Q1", "Q2", "Q3", "FY")
FLOW_PERIODS = ("Q1", "Q2", "Q3", "Q4", "FY")
FOUR_QUARTERS = ("Q1", "Q2", "Q3", "Q4")
Derivation = Literal["reported", "ytd_difference", "fy_minus_9m", "sum_of_quarters"]
SlotKind = Literal["stock", "cum", "disc"]

_YEAR_FRAME = re.compile(r"CY\d{4}")
_QUARTER_FRAME = re.compile(r"CY\d{4}Q[1-4]")


class IdentifiedFact(NamedTuple):
    """A stored fact and its `financial_facts.id`, for provenance."""

    id: int
    fact: "Fact"


class FilingRow(NamedTuple):
    """What the calendar needs of a `filings` row."""

    accession_no: str
    form_type: str
    filing_date: date
    period_of_report: date | None
    fiscal_year: int | None
    fiscal_period: str | None


class Slot(NamedTuple):
    """A place a fact can fill: a balance-sheet date, a cumulative figure or a discrete period.

    `period` is Q1..Q3 or FY; a discrete slot of period FY is the fourth quarter.
    """

    kind: SlotKind
    fiscal_year: int
    period: str


@dataclass(frozen=True)
class FiscalYear:
    """One fiscal year of one company, from its filings (spec 6.2)."""

    fiscal_year: int
    ends: Mapping[str, date]  # Q1, Q2, Q3, FY -> the period_of_report of the filing labelled so
    fy_start: date | None


@dataclass(frozen=True)
class Calendar:
    """The company's fiscal years, and the ways to find a period from a date or an accession."""

    years: Mapping[int, FiscalYear]
    by_end: Mapping[date, tuple[int, str]]
    by_accession: Mapping[str, tuple[int, str]]
    warnings: Counter[str]

    def previous_end(self, fiscal_year: int, period: str) -> date | None:
        """The end of the period before this one; for Q1, the day before the fiscal year starts."""
        year = self.years[fiscal_year]
        if period == "Q1":
            return None if year.fy_start is None else year.fy_start - timedelta(days=1)
        return year.ends.get({"Q2": "Q1", "Q3": "Q2", "FY": "Q3"}[period])


def build_calendar(filings: Sequence[FilingRow], facts: Sequence[IdentifiedFact]) -> Calendar:
    """The fiscal calendar from labelled 10-K and 10-Q rows and the 10-Ks' own annual facts (6.2).

    A label used by two filings goes to the later `filing_date` (`duplicate_label` is counted).
    A year's start is the earliest start among the 10-K's own facts that end at the year end and
    last 300 to 380 days; failing that, the day after the previous year's end.
    """
    warnings: Counter[str] = Counter()
    chosen: dict[tuple[int, str], FilingRow] = {}
    for row in sorted(filings, key=lambda r: (r.filing_date, r.accession_no)):
        if row.fiscal_year is None or row.fiscal_period is None or row.period_of_report is None:
            continue
        if row.fiscal_period not in STOCK_PERIODS:
            continue
        key = (row.fiscal_year, row.fiscal_period)
        if key in chosen:
            warnings["duplicate_label"] += 1
        chosen[key] = row
    annual_starts: dict[tuple[str, date], date] = {}
    for stored in facts:
        fact = stored.fact
        if fact.period_start is None:
            continue
        days = (fact.period_end - fact.period_start).days + 1
        if ANNUAL_MIN_DAYS <= days <= ANNUAL_MAX_DAYS:
            key2 = (fact.accession_no, fact.period_end)
            annual_starts[key2] = min(fact.period_start, annual_starts.get(key2, fact.period_start))
    years: dict[int, FiscalYear] = {}
    for fiscal_year in sorted({year for year, _ in chosen}):
        ends = {p: chosen[(y, p)].period_of_report for (y, p) in chosen if y == fiscal_year}
        clean = {p: end for p, end in ends.items() if end is not None}
        start = None
        if "FY" in clean:
            start = annual_starts.get((chosen[(fiscal_year, "FY")].accession_no, clean["FY"]))
        if start is None and fiscal_year - 1 in years and "FY" in years[fiscal_year - 1].ends:
            start = years[fiscal_year - 1].ends["FY"] + timedelta(days=1)
        years[fiscal_year] = FiscalYear(fiscal_year, clean, start)
    by_end = {end: (y.fiscal_year, p) for y in years.values() for p, end in y.ends.items()}
    by_accession = {row.accession_no: key for key, row in chosen.items()}
    return Calendar(years, by_end, by_accession, warnings)


def classify(stored: IdentifiedFact, calendar: Calendar) -> tuple[list[Slot], str | None]:
    """The slots a fact fills, or why it fills none (spec 6.3).

    By date only: a balance-sheet date or a duration ending at a calendar period end is a stock,
    a cumulative figure (it starts where the fiscal year starts) or a discrete period (it starts
    the day after the previous period ended). A cover-page `dei` fact belongs to its accession's
    period. The reason is `outside_calendar` (the period is not in any fiscal year we hold),
    `odd_period` or `shape_conflict` (its frame disagrees with its dates).
    """
    fact = stored.fact
    if fact.period_start is None:
        owner = (
            calendar.by_accession.get(fact.accession_no)
            if fact.taxonomy == "dei"
            else calendar.by_end.get(fact.period_end)
        )
        if owner is None:
            return [], "outside_calendar"
        slots = [Slot("stock", *owner)]
    else:
        owner = calendar.by_end.get(fact.period_end)
        if owner is None:
            return [], "outside_calendar"
        year = calendar.years[owner[0]]
        slots = _duration_slots(fact, calendar, year, owner[1])
        if not slots:
            return [], "odd_period"
    if _frame_conflicts(fact, slots):
        return [], "shape_conflict"
    return slots, None


def _duration_slots(fact: "Fact", calendar: Calendar, year: FiscalYear, period: str) -> list[Slot]:
    assert fact.period_start is not None
    slack = timedelta(days=START_TOLERANCE_DAYS)
    previous = calendar.previous_end(year.fiscal_year, period)
    slots: list[Slot] = []
    if year.fy_start is not None and abs(fact.period_start - year.fy_start) <= slack:
        slots.append(Slot("cum", year.fiscal_year, period))
        if period == "Q1":
            slots.append(Slot("disc", year.fiscal_year, "Q1"))
    elif previous is not None and abs(fact.period_start - (previous + timedelta(days=1))) <= slack:
        slots.append(Slot("disc", year.fiscal_year, period))
    return slots


def _frame_conflicts(fact: "Fact", slots: Sequence[Slot]) -> bool:
    """Whether the SEC's frame contradicts the shape the dates gave (spec 6.3)."""
    frame = fact.frame
    if frame is None:
        return False
    if fact.period_start is None:
        return not frame.endswith("I")
    if frame.endswith("I"):
        return True
    is_year = Slot("cum", slots[0].fiscal_year, "FY") in slots
    is_quarter = any(s.kind == "disc" for s in slots)
    if is_year:
        return _YEAR_FRAME.fullmatch(frame) is None
    if is_quarter:
        return _QUARTER_FRAME.fullmatch(frame) is None
    return True  # six and nine months carry no frame


@dataclass(frozen=True)
class Pick:
    """The value of a slot, the filing that first printed it, and whether it was revised.

    `stored` is the earliest filing of the final run of equal raw values (spec 6.4), so the
    citation is a filing that prints the number; `last_filed_on` is the latest filing that prints
    it too. `value` is on today's share basis and `factor` is what the raw figure was multiplied by
    (6.11). `restated` is true when a filing changed the value by more than a rounding and no
    split explains the change (6.5).
    """

    stored: IdentifiedFact
    restated: bool
    value: Decimal
    factor: Decimal = Decimal(1)
    last_filed_on: date | None = None
    previous: Decimal | None = None  # the value this one replaced, on today's basis


def final_run_start(ordered: Sequence[IdentifiedFact]) -> int:
    """Where the last run of exactly equal raw values begins in filing order (spec 6.4)."""
    start = len(ordered) - 1
    while start > 0 and ordered[start - 1].fact.value == ordered[-1].fact.value:
        start -= 1
    return start


# Half the last printed digit, which a split scales: a per-share figure is printed to the cent,
# a share count to the million. Two figures on different bases agree if they differ by no more.
HALF_UNIT = {PER_SHARE_UNIT: Decimal("0.005"), SHARE_COUNT_UNIT: Decimal(500_000)}


def same_at_another_scale(one: Decimal, other: Decimal) -> bool:
    """One share count in shares, and the same one in thousands or millions (spec 6.13)."""
    small, large = sorted((abs(one), abs(other)))
    return small > 0 and any(
        abs(large / (small * scale) - 1) <= RESTATED_TOLERANCE for scale in SHARE_SCALES
    )


def is_revision(
    before: IdentifiedFact,
    after: IdentifiedFact,
    unit: str,
    factor_after: Callable[[date], Decimal] | None,
) -> bool:
    """Whether the later figure revises the earlier one, rather than rounding or splitting it."""
    old, new = before.fact.value, after.fact.value
    if unit == SHARE_COUNT_UNIT and same_at_another_scale(old, new):
        return False
    if factor_after is None or unit not in HALF_UNIT:
        return abs(new - old) > RESTATED_TOLERANCE * abs(old) if old else new != old
    old_factor = factor_after(before.fact.filed_on)
    new_factor = factor_after(after.fact.filed_on)
    moved_old = on_current_basis(old, unit, old_factor)
    moved_new = on_current_basis(new, unit, new_factor)
    allowance = Decimal(0)
    if old_factor != new_factor:  # a split lies between them: each figure's rounding is scaled
        scale = (
            (1 / old_factor + 1 / new_factor)
            if unit == PER_SHARE_UNIT
            else (old_factor + new_factor)
        )
        allowance = HALF_UNIT[unit] * scale
    return abs(moved_new - moved_old) > RESTATED_TOLERANCE * abs(moved_old) + allowance


def latest(
    candidates: Sequence[IdentifiedFact],
    factor_after: Callable[[date], Decimal] | None = None,
    unit: str = "USD",
) -> Pick:
    """The latest filed value of a slot, cited to the first filing that printed it (spec 6.4).

    Filings are taken in order and their raw values grouped into runs of exactly equal ones; a
    split changes the raw value, so it ends a run. The value is the last run's, and the citation is
    that run's earliest filing: a filing that prints the number, the first to do so. A value moves
    to a later filing only when it changes. `restated` is set if any step from one filing's value
    to the next is a revision (`is_revision`), which a split or a rounding is not (6.5).

    With `factor_after` (filing date -> split factor), the value is moved to today's share basis
    (6.11). The factor is keyed on the filing date of the citation, never on the period end.
    """
    ordered = sorted(candidates, key=lambda s: (s.fact.filed_on, s.fact.accession_no, s.id))
    start = final_run_start(ordered)
    restated = any(
        is_revision(a, b, unit, factor_after)
        for a, b in pairwise(ordered)
        if a.fact.value != b.fact.value
    )
    factor = Decimal(1)
    if factor_after is not None and unit in (SHARE_COUNT_UNIT, PER_SHARE_UNIT):
        factor = factor_after(ordered[start].fact.filed_on)
    value = on_current_basis(ordered[start].fact.value, unit, factor)
    previous = None
    if start > 0:
        before = ordered[start - 1]
        before_factor = factor
        if factor_after is not None and unit in (SHARE_COUNT_UNIT, PER_SHARE_UNIT):
            before_factor = factor_after(before.fact.filed_on)
        previous = on_current_basis(before.fact.value, unit, before_factor)
    return Pick(ordered[start], restated, value, factor, ordered[-1].fact.filed_on, previous)


@dataclass(frozen=True)
class ResolvedRow:
    """One metrics_resolved row, before it has an id (spec 3.2)."""

    metric: str
    fiscal_year: int
    fiscal_period: str
    period_start: date | None
    period_end: date
    value: Decimal
    unit: str
    source_concept: str
    source_accession: str
    source_fact_ids: tuple[int, ...]
    derivation: Derivation
    restated: bool
    split_factor: Decimal = Decimal(1)  # of the fact (the later figure of a difference), 6.11
    unit_scale: Decimal = Decimal(1)  # what a share count filed in millions was multiplied by, 6.13
    mixed_basis: bool = False  # the quarters of this year do not add up to it, 6.12


@dataclass
class ResolveResult:
    rows: list[ResolvedRow] = field(default_factory=list)
    warnings: Counter[str] = field(default_factory=Counter)
    concept_usage: dict[str, Counter[str]] = field(default_factory=dict)
    no_series: list[str] = field(default_factory=list)  # metrics with no concept at all
    # metric -> periods the single concept of a `choice: company` metric lacks, that another has
    lost_periods: dict[str, int] = field(default_factory=dict)
    # metric -> (concept of the previous build, concept chosen now) where they differ
    choice_changed: dict[str, tuple[str, str]] = field(default_factory=dict)
    # (metric, fiscal year, period, value refused, sum of the reported quarters inside it)
    cumulative_refusals: list[tuple[str, int, str, Decimal, Decimal]] = field(default_factory=list)


Slots = Mapping[tuple[str, str], Mapping[Slot, Pick]]  # (concept key, unit) -> slot -> pick
Printed = Mapping[tuple[str, str], Mapping[Slot, Sequence[IdentifiedFact]]]  # and every filing's


def adds_up(quarters: Decimal, year: Decimal, unit: str) -> bool:
    """Whether the sum of four quarters is the year, but for rounding (spec 6.12)."""
    if unit == PER_SHARE_UNIT:
        return abs(quarters - year) <= SUM_PER_SHARE
    return abs(quarters - year) <= SUM_RELATIVE * abs(year) + SUM_ABSOLUTE


def group_slots(
    facts: Sequence[IdentifiedFact],
    calendar: Calendar,
    warnings: Counter[str],
) -> tuple[Printed, dict[str, set[str]]]:
    """Every fact placed in its slots, as each filing prints it; also each concept's units (6.9)."""
    grouped: dict[tuple[str, str], dict[Slot, list[IdentifiedFact]]] = {}
    units: dict[str, set[str]] = {}
    odd: set[tuple[str, date | None, date]] = set()
    for stored in facts:
        fact = stored.fact
        key = f"{fact.taxonomy}:{fact.concept}"
        units.setdefault(key, set()).add(fact.unit)
        slots, reason = classify(stored, calendar)
        place = (key, fact.period_start, fact.period_end)
        if reason in ("odd_period", "shape_conflict") and place not in odd:
            odd.add(place)
            warnings[reason] += 1
        for slot in slots:
            grouped.setdefault((key, fact.unit), {}).setdefault(slot, []).append(stored)
    return grouped, units


def pick_slots(
    printed: Printed, factor_after: Callable[[date], Decimal] | None = None
) -> dict[tuple[str, str], dict[Slot, Pick]]:
    """One value for every slot: the latest (spec 6.4)."""
    return {
        group: {
            slot: latest(candidates, factor_after, group[1]) for slot, candidates in by_slot.items()
        }
        for group, by_slot in printed.items()
    }


def resolve_company(
    ticker: str,
    facts: Sequence[IdentifiedFact],
    calendar: Calendar,
    concept_map: ConceptMap,
    splits: SplitTable | None = None,
    previous_choice: Mapping[str, str] | None = None,
) -> ResolveResult:
    """Every metric of one company, period by period (spec 6).

    `previous_choice` maps a metric to the concept its rows were last built from.
    """
    result = ResolveResult()
    result.warnings.update(calendar.warnings)

    def factor_after(filed_on: date) -> Decimal:
        return splits.factor_after(ticker, filed_on) if splits is not None else Decimal(1)

    printed, units = group_slots(facts, calendar, result.warnings)
    slots = pick_slots(printed, factor_after)
    for metric, spec in concept_map.metrics.items():
        concepts = concept_map.concepts_for(metric, ticker)
        for concept in concepts:
            if spec.unit not in units.get(concept, {spec.unit}):
                result.warnings["unit_mismatch"] += 1
        usable = [c for c in concepts if (c, spec.unit) in slots]
        if spec.choice == "company" and usable:
            previous = (previous_choice or {}).get(metric)
            usable = [
                choose_company_concept(metric, spec, usable, slots, calendar, result, previous)
            ]
        if not usable:
            result.no_series.append(metric)
            continue
        by_concept = {c: slots[(c, spec.unit)] for c in usable}
        filings = {c: printed[(c, spec.unit)] for c in usable}
        resolver = _Resolver(metric, spec, calendar, by_concept, result, filings, factor_after)
        for fiscal_year in sorted(calendar.years):
            resolver.year(fiscal_year)
        resolver.finish()
    result.rows = with_share_scale(result.rows, result.warnings)
    if result.cumulative_refusals:
        result.warnings["cumulative_refused"] = len(result.cumulative_refusals)
    return result


def covered_periods(
    by_slot: Mapping[Slot, Pick], calendar: Calendar, spec: MetricSpec
) -> set[tuple[int, str]]:
    """The periods of the calendar a concept has a value for (Q4 of a flow is not counted)."""
    kinds: tuple[SlotKind, ...] = ("stock",) if spec.kind == "stock" else ("cum", "disc")
    return {
        (fiscal_year, period)
        for fiscal_year, year in calendar.years.items()
        for period in STOCK_PERIODS
        if period in year.ends and any(Slot(kind, fiscal_year, period) in by_slot for kind in kinds)
    }


def _revised_after(pick: Pick, other: Pick) -> Decimal:
    """How far a figure was revised by a filing later than the last one that printed the other."""
    if (
        not pick.restated
        or pick.previous is None
        or other.last_filed_on is None
        or pick.stored.fact.filed_on <= other.last_filed_on
    ):
        return Decimal(0)
    return abs(pick.value - pick.previous)


PERIOD_RANK = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "FY": 5}


def choose_company_concept(
    metric: str,
    spec: MetricSpec,
    usable: Sequence[str],
    slots: Slots,
    calendar: Calendar,
    result: ResolveResult,
    previous: str | None = None,
) -> str:
    """The one concept of a `choice: company` metric (spec 6.6), and the periods that costs.

    `by: order` takes the first concept that has any value. `by: coverage` takes, among the
    concepts that have a value for the company's newest period, the one with a value for the most
    periods, ties going to the order of the map: losing the newest value is worse than losing the
    oldest. The periods another concept has and the chosen one lacks are counted, in
    `lost_periods` and the `periods_lost` warning. A choice that differs from `previous`, the
    concept the company's rows were last built from, is counted as `concept_choice_changed`, so a
    new filing cannot flip a whole series unseen.
    """
    covered = {c: covered_periods(slots[(c, spec.unit)], calendar, spec) for c in usable}
    if spec.by == "order":
        chosen = usable[0]
    else:
        newest = max(set().union(*covered.values()), key=lambda p: (p[0], PERIOD_RANK[p[1]]))
        eligible = [c for c in usable if newest in covered[c]]
        chosen = max(eligible, key=lambda c: (len(covered[c]), -usable.index(c)))
    lost = len(set().union(*covered.values()) - covered[chosen])
    if lost:
        result.lost_periods[metric] = lost
        result.warnings["periods_lost"] += lost
    if previous is not None and previous != chosen:
        result.choice_changed[metric] = (previous, chosen)
        result.warnings["concept_choice_changed"] += 1
    return chosen


class _Resolver:
    """The rows of one metric for one company."""

    def __init__(
        self,
        metric: str,
        spec: MetricSpec,
        calendar: Calendar,
        by_concept: Mapping[str, Mapping[Slot, Pick]],
        result: ResolveResult,
        printed: Mapping[str, Mapping[Slot, Sequence[IdentifiedFact]]],
        factor_after: Callable[[date], Decimal],
    ) -> None:
        self.metric, self.spec, self.calendar = metric, spec, calendar
        self.by_concept, self.result = by_concept, result
        self.printed, self.factor_after = printed, factor_after
        self.rows: dict[tuple[int, str], ResolvedRow] = {}

    def year(self, fiscal_year: int) -> None:
        ends = self.calendar.years[fiscal_year].ends
        periods = STOCK_PERIODS if self.spec.kind == "stock" else FLOW_PERIODS
        for period in periods:
            if period == "Q4":
                if "FY" in ends and "Q3" in ends:
                    self._flow(fiscal_year, "Q4")
            elif period in ends:
                if self.spec.kind == "stock":
                    self._stock(fiscal_year, period)
                else:
                    self._flow(fiscal_year, period)
        if self.spec.kind == "flow" and self.spec.additive:
            self._use_exact_quarters(fiscal_year)
            self._make_the_year_add_up(fiscal_year)

    def finish(self) -> None:
        """Hand the rows over, once every year is settled."""
        self._drop_quarterly_rates()
        for row in self.rows.values():
            self.result.rows.append(row)
            self.result.concept_usage.setdefault(self.metric, Counter())[row.source_concept] += 1
            if row.restated:
                self.result.warnings["restated"] += 1

    # -- stocks ------------------------------------------------------------------------

    def _stock(self, fiscal_year: int, period: str) -> None:
        found = self._first(Slot("stock", fiscal_year, period))
        if found is None:
            return
        concept, pick = found
        fact = pick.stored.fact
        self._add(
            fiscal_year,
            period,
            None,
            self.calendar.years[fiscal_year].ends[period],
            concept,
            pick.value,
            fact.accession_no,
            (pick.stored.id,),
            "reported",
            pick.restated,
            pick.factor,
        )

    # -- flows -------------------------------------------------------------------------

    def _flow(self, fiscal_year: int, period: str) -> None:
        year = self.calendar.years[fiscal_year]
        end = year.ends["FY" if period in ("Q4", "FY") else period]
        if period == "FY":
            found = self._first(Slot("cum", fiscal_year, "FY"))
            if found is not None and self._below_quarters(fiscal_year, "FY", found[1].value):
                found = None
            if found is not None:
                concept, pick = found
                fact = pick.stored.fact
                self._add(
                    fiscal_year,
                    "FY",
                    fact.period_start,
                    end,
                    concept,
                    pick.value,
                    fact.accession_no,
                    (pick.stored.id,),
                    "reported",
                    pick.restated,
                    pick.factor,
                )
            return
        disc_period = "FY" if period == "Q4" else period
        reported = self._first(Slot("disc", fiscal_year, disc_period))
        derived = self._difference(fiscal_year, period) if self.spec.additive else None
        if derived is not None and derived.refusal is not None:
            if reported is None:  # a row is lost; with a reported value nothing is
                self.result.warnings[derived.refusal] += 1
            derived = None
        if reported is not None:
            concept, pick = reported
            fact = pick.stored.fact
            if derived is not None and derived.concept == concept:
                tolerance = CONFLICT_TOLERANCE * abs(pick.value) + CONFLICT_ABSOLUTE
                if abs(derived.value - pick.value) > tolerance:
                    self.result.warnings["derivation_conflict"] += 1
            self._add(
                fiscal_year,
                period,
                fact.period_start,
                end,
                concept,
                pick.value,
                fact.accession_no,
                (pick.stored.id,),
                "reported",
                pick.restated,
                pick.factor,
            )
        elif derived is not None:
            self._add(
                fiscal_year,
                period,
                derived.start,
                end,
                derived.concept,
                derived.value,
                derived.accession,
                derived.ids,
                derived.derivation,
                derived.restated,
                derived.split_factor,
            )

    def _difference(self, fiscal_year: int, period: str) -> "_Derived | None":
        """The first concept with both cumulative figures: this period minus the one before."""
        later = "FY" if period == "Q4" else period
        earlier = {"Q2": "Q1", "Q3": "Q2", "Q4": "Q3"}.get(period)
        if earlier is None:
            return None
        previous_end = self.calendar.previous_end(fiscal_year, later)
        for concept, slots in self.by_concept.items():
            big = slots.get(Slot("cum", fiscal_year, later))
            small = slots.get(Slot("cum", fiscal_year, earlier))
            if big is None or small is None or previous_end is None:
                continue
            value = big.value - small.value
            return _Derived(
                concept=concept,
                value=value,
                start=previous_end + timedelta(days=1),
                accession=big.stored.fact.accession_no,
                ids=(big.stored.id, small.stored.id),
                derivation="fy_minus_9m" if period == "Q4" else "ytd_difference",
                restated=big.restated or small.restated,
                split_factor=big.factor,
                refusal=self._refusal(big, small, value, fiscal_year, later, earlier),
            )
        return None

    def _below_quarters(self, fiscal_year: int, period: str, value: Decimal) -> bool:
        """Whether a year or year-to-date figure is below the quarters reported inside it.

        Only for a metric with `cumulative_floor`. A figure smaller than the sum of its own quarters
        (beyond `CUMULATIVE_TOLERANCE` and half a cent per quarter) is not a cumulative figure:
        Visa tags its quarterly rate for the year. It is refused, recorded in
        `cumulative_refusals`, and a derived quarter lost to it is counted as
        `cumulative_below_quarters`.
        """
        if not self.spec.cumulative_floor or period == "Q1":
            return False
        inside = {"Q2": ("Q1", "Q2"), "Q3": ("Q1", "Q2", "Q3"), "FY": ("Q1", "Q2", "Q3", "FY")}[
            period
        ]
        total = Decimal(0)
        counted = 0
        for quarter in inside:
            slot = Slot("disc", fiscal_year, quarter)
            picks = [slots[slot] for slots in self.by_concept.values() if slot in slots]
            if picks:
                total += picks[0].value
                counted += 1
        allowance = total * CUMULATIVE_TOLERANCE + CUMULATIVE_ROUNDING * counted
        if total > 0 and value < total - allowance:
            refusal = (self.metric, fiscal_year, period, value, total)
            if refusal not in self.result.cumulative_refusals:
                self.result.cumulative_refusals.append(refusal)
            return True
        return False

    def _refusal(
        self, big: Pick, small: Pick, value: Decimal, fiscal_year: int, later: str, earlier: str
    ) -> str | None:
        """Why this difference must not become a row (spec 6.7), or None.

        `derived_basis`: one figure was revised by a filing that came after the other was last
        printed, by more than `RECAST_TOLERANCE` of the result, so the two may be on different
        bases (a recast, restated for discontinued operations). `derived_impossible`: the result
        is below zero for a metric that cannot be. `cumulative_below_quarters`: one of the two
        cumulative figures is below the quarters reported inside it (`_below_quarters`). A value is
        better missing than wrong.
        """
        below_big = self._below_quarters(fiscal_year, later, big.value)
        below_small = self._below_quarters(fiscal_year, earlier, small.value)  # both are logged
        if below_big or below_small:
            return "cumulative_below_quarters"
        shift = max(_revised_after(big, small), _revised_after(small, big))
        if shift > RECAST_TOLERANCE * abs(value):
            return "derived_basis"
        if self.spec.non_negative and value < 0:
            return "derived_impossible"
        return None

    # -- a year and its quarters (spec 6.12) ---------------------------------------------

    def _use_exact_quarters(self, fiscal_year: int) -> None:
        """A quarter printed rounded to 0.1 bn gives way to the exact difference around it.

        Cisco prints 1,500 M for a quarter of dividends, and 1,520 M and 3,041 M for the three and
        the six months: the quarter was 1,521 M.
        """
        if self.spec.unit != "USD":
            return
        for period in ("Q2", "Q3", "Q4"):
            row = self.rows.get((fiscal_year, period))
            if row is None or row.derivation != "reported" or not row.value:
                continue
            exact = self._difference(fiscal_year, period)
            if (
                row.value % ROUNDED_TO == 0
                and exact is not None
                and exact.refusal is None
                and exact.concept == row.source_concept
                and exact.value % ROUNDED_TO != 0
                and abs(exact.value - row.value) <= ROUNDED_TO / 2
            ):
                self._put_derived(fiscal_year, period, row.period_end, exact)

    def _make_the_year_add_up(self, fiscal_year: int) -> None:
        """Where four quarters are not their year, take the figures that belong together.

        A filing often prints some periods of a year again and not the others, and then the latest
        value of each is from two bases. Each way out below is taken only if the result adds up,
        which is its proof. If none does, the values stay as they are and say so (`mixed_basis`).
        """
        quarters = self._quarters(fiscal_year)
        if quarters is None:
            return
        year = self.rows.get((fiscal_year, "FY"))
        refused = any(r[:3] == (self.metric, fiscal_year, "FY") for r in self._refusals())
        if year is None and not refused:
            return
        if year is not None and self._is_sum(quarters, year.value):
            return
        if year is None:
            if not self._take_one_filing(fiscal_year):
                self._sum_the_quarters(fiscal_year, quarters, year)
            return
        if (  # the newest figures first: quarters that are later than any figure for the year
            self._sum_the_quarters(fiscal_year, quarters, year)
            or self._take_one_filing(fiscal_year)
            or self._take_newer_differences(fiscal_year, quarters, year)
        ):
            return
        self.result.warnings["mixed_basis"] += 1
        for period in FLOW_PERIODS:
            key = (fiscal_year, period)
            self.rows[key] = replace(self.rows[key], mixed_basis=True)

    def _quarters(self, fiscal_year: int) -> dict[str, ResolvedRow] | None:
        found = {
            q: self.rows[(fiscal_year, q)] for q in FOUR_QUARTERS if (fiscal_year, q) in self.rows
        }
        return found if len(found) == len(FOUR_QUARTERS) else None

    def _refusals(self) -> list[tuple[str, int, str, Decimal, Decimal]]:
        return self.result.cumulative_refusals

    def _is_sum(self, quarters: Mapping[str, ResolvedRow], year: Decimal) -> bool:
        return adds_up(sum((q.value for q in quarters.values()), Decimal(0)), year, self.spec.unit)

    def _newest_year(self, fiscal_year: int) -> Pick | None:
        """The company's latest figure for the year, under whichever concept it is."""
        slot = self._slot(fiscal_year, "FY")
        years = [slots[slot] for slots in self.by_concept.values() if slot in slots]
        return max(years, key=lambda pick: pick.last_filed_on or date.min, default=None)

    def _take_one_filing(self, fiscal_year: int) -> bool:
        """The newest filing that prints all four quarters and the year, if they add up.

        Its year must still be the company's latest figure for it. Marathon Petroleum's 10-K of
        2021 prints all of 2019 again, under another concept than the 10-K of 2020.
        """
        newest = self._newest_year(fiscal_year)
        if newest is None:
            return False
        for concept, printed in self.printed.items():
            slots = {p: self._slot(fiscal_year, p) for p in FLOW_PERIODS}
            if any(slot not in printed for slot in slots.values()):
                continue
            filings = set.intersection(
                *(
                    {(f.fact.filed_on, f.fact.accession_no) for f in printed[s]}
                    for s in slots.values()
                )
            )
            for filing in sorted(filings, reverse=True):
                picks = {
                    period: latest(
                        [
                            f
                            for f in printed[slot]
                            if (f.fact.filed_on, f.fact.accession_no) <= filing
                        ],
                        self.factor_after,
                        self.spec.unit,
                    )
                    for period, slot in slots.items()
                }
                total = sum((picks[q].value for q in FOUR_QUARTERS), Decimal(0))
                year = picks["FY"].value
                if year == newest.value and adds_up(total, year, self.spec.unit):
                    for period, pick in picks.items():
                        self._put_reported(fiscal_year, period, concept, pick)
                    # with the right quarters beside it, a year that was refused is right too
                    self.result.cumulative_refusals = [
                        r for r in self._refusals() if r[:3] != (self.metric, fiscal_year, "FY")
                    ]
                    return True
        return False

    def _take_newer_differences(
        self, fiscal_year: int, quarters: Mapping[str, ResolvedRow], year: ResolvedRow
    ) -> bool:
        """Quarters last printed before the longer periods around them were revised.

        McDonald's revised its year and its nine months of 2019, and never printed the fourth
        quarter again: the new one is their difference.
        """
        newer = {
            period: found
            for period, row in quarters.items()
            if (found := self._newer_difference(fiscal_year, period, row)) is not None
        }
        values = {p: newer[p].value if p in newer else row.value for p, row in quarters.items()}
        if not newer or not adds_up(sum(values.values(), Decimal(0)), year.value, self.spec.unit):
            return False
        for period, found in newer.items():
            self._put_derived(fiscal_year, period, quarters[period].period_end, found)
        return True

    def _newer_difference(
        self, fiscal_year: int, period: str, row: ResolvedRow
    ) -> "_Derived | None":
        slots = self.by_concept[row.source_concept]
        quarter = slots.get(self._slot(fiscal_year, period))
        # the first quarter is the first six months without the second quarter
        pair = {
            "Q1": (Slot("cum", fiscal_year, "Q2"), Slot("disc", fiscal_year, "Q2")),
            "Q2": (Slot("cum", fiscal_year, "Q2"), Slot("cum", fiscal_year, "Q1")),
            "Q3": (Slot("cum", fiscal_year, "Q3"), Slot("cum", fiscal_year, "Q2")),
            "Q4": (Slot("cum", fiscal_year, "FY"), Slot("cum", fiscal_year, "Q3")),
        }[period]
        big, small = slots.get(pair[0]), slots.get(pair[1])
        if row.derivation != "reported" or quarter is None or big is None or small is None:
            return None
        last = quarter.last_filed_on
        start = row.period_start
        if last is None or start is None:
            return None
        if big.stored.fact.filed_on <= last or small.stored.fact.filed_on <= last:
            return None
        return _Derived(
            concept=row.source_concept,
            value=big.value - small.value,
            start=start,
            accession=big.stored.fact.accession_no,
            ids=(big.stored.id, small.stored.id),
            derivation="fy_minus_9m" if period == "Q4" else "ytd_difference",
            restated=big.restated or small.restated,
            split_factor=big.factor,
        )

    def _sum_the_quarters(
        self, fiscal_year: int, quarters: Mapping[str, ResolvedRow], year: ResolvedRow | None
    ) -> bool:
        """The year as the sum of four quarters that one filing prints with their latest values.

        For a year that was refused (Visa tags one quarter's dividend for it), and for one that the
        filing does not print again and no later one does (General Electric's costs of 2020).
        """
        concepts = {q.source_concept for q in quarters.values()}
        if len(concepts) != 1 or any(q.derivation != "reported" for q in quarters.values()):
            return False
        concept = concepts.pop()
        printed, slots = self.printed[concept], self.by_concept[concept]
        filings = set.intersection(
            *(
                {
                    (f.fact.filed_on, f.fact.accession_no)
                    for f in printed[self._slot(fiscal_year, period)]
                    if f.fact.value == slots[self._slot(fiscal_year, period)].stored.fact.value
                }
                for period in FOUR_QUARTERS
            )
        )
        if not filings:
            return False
        filed_on, accession = max(filings)
        if year is not None:
            newest = self._newest_year(fiscal_year)
            last = newest.last_filed_on if newest is not None else None
            if year.source_concept != concept or last is None or filed_on <= last:
                return False
        self.rows[(fiscal_year, "FY")] = ResolvedRow(
            metric=self.metric,
            fiscal_year=fiscal_year,
            fiscal_period="FY",
            period_start=quarters["Q1"].period_start,
            period_end=quarters["Q4"].period_end,
            value=sum((q.value for q in quarters.values()), Decimal(0)),
            unit=self.spec.unit,
            source_concept=concept,
            source_accession=accession,
            source_fact_ids=tuple(q.source_fact_ids[0] for q in quarters.values()),
            derivation="sum_of_quarters",
            restated=any(q.restated for q in quarters.values()),
            split_factor=quarters["Q4"].split_factor,
        )
        return True

    def _drop_quarterly_rates(self) -> None:
        """Years of a company that tags one quarter's rate for the whole year (spec 6.7).

        Two refused years that equal their first quarter show the habit. Another year of it with no
        quarters to compare, Visa's 0.32 for 2021, cannot be trusted, and missing is better.
        """
        rates = [
            fiscal_year
            for metric, fiscal_year, period, value, _ in self._refusals()
            if metric == self.metric
            and period == "FY"
            and (fiscal_year, "Q1") in self.rows
            and self.rows[(fiscal_year, "Q1")].value == value
        ]
        if len(rates) < QUARTERLY_RATE_YEARS:
            return
        for (fiscal_year, period), row in list(self.rows.items()):
            if period == "FY" and row.derivation == "reported" and not self._quarters(fiscal_year):
                del self.rows[(fiscal_year, period)]
                self.result.warnings["quarterly_rate_refused"] += 1

    # -- shared ------------------------------------------------------------------------

    @staticmethod
    def _slot(fiscal_year: int, period: str) -> Slot:
        """Where a filing prints a quarter, or the year, as one figure."""
        if period == "FY":
            return Slot("cum", fiscal_year, "FY")
        return Slot("disc", fiscal_year, "FY" if period == "Q4" else period)

    def _put_reported(self, fiscal_year: int, period: str, concept: str, pick: Pick) -> None:
        fact = pick.stored.fact
        self._add(
            fiscal_year,
            period,
            fact.period_start,
            fact.period_end,
            concept,
            pick.value,
            fact.accession_no,
            (pick.stored.id,),
            "reported",
            pick.restated,
            pick.factor,
        )

    def _put_derived(self, fiscal_year: int, period: str, end: date, derived: "_Derived") -> None:
        self._add(
            fiscal_year,
            period,
            derived.start,
            end,
            derived.concept,
            derived.value,
            derived.accession,
            derived.ids,
            derived.derivation,
            derived.restated,
            derived.split_factor,
        )

    def _first(self, slot: Slot) -> tuple[str, Pick] | None:
        """The first concept with a pick for the slot; counts two concepts that disagree (6.6)."""
        picks = [(c, s[slot]) for c, s in self.by_concept.items() if slot in s]
        if not picks:
            return None
        if len(picks) > 1:
            first = picks[0][1].value
            if any(abs(p.value - first) > CONFLICT_TOLERANCE * abs(first) for _, p in picks[1:]):
                self.result.warnings["concept_conflict"] += 1
        return picks[0]

    def _add(
        self,
        fiscal_year: int,
        period: str,
        start: date | None,
        end: date,
        concept: str,
        value: Decimal,
        accession: str,
        ids: tuple[int, ...],
        derivation: Derivation,
        restated: bool,
        split_factor: Decimal,
    ) -> None:
        self.rows[(fiscal_year, period)] = ResolvedRow(
            metric=self.metric,
            fiscal_year=fiscal_year,
            fiscal_period=period,
            period_start=start,
            period_end=end,
            value=value,
            unit=self.spec.unit,
            source_concept=concept,
            source_accession=accession,
            source_fact_ids=ids,
            derivation=derivation,
            restated=restated,
            split_factor=split_factor,
        )


@dataclass(frozen=True)
class _Derived:
    concept: str
    value: Decimal
    start: date
    accession: str
    ids: tuple[int, ...]
    derivation: Derivation
    restated: bool
    split_factor: Decimal
    refusal: str | None = None


# --------------------------------------------------------------------------------------
# Share counts filed in thousands or millions (spec 6.13)
# --------------------------------------------------------------------------------------

DILUTED_SHARES = "diluted_shares"


def implied_shares(rows: Sequence[ResolvedRow]) -> dict[tuple[int, str], Decimal]:
    """Net income / diluted EPS of each period that has both: about how many shares there were."""
    values = {(r.metric, r.fiscal_year, r.fiscal_period): r.value for r in rows}
    return {
        (year, period): values[("net_income", year, period)] / eps
        for (metric, year, period), eps in values.items()
        if metric == "eps_diluted" and eps and ("net_income", year, period) in values
    }


def with_share_scale(rows: list[ResolvedRow], warnings: Counter[str]) -> list[ResolvedRow]:
    """The rows, with share counts that were filed in thousands or millions in shares.

    McDonald's tags 751.8 where its statement says "in millions". Net income / EPS says how many
    shares there were, so a count is changed only if it agrees with that after one of
    `SHARE_SCALES`. A count with no EPS needs the year beside it: the same scale proved for the
    company, and about as many shares.
    """
    implied = implied_shares(rows)
    counts = {
        (r.fiscal_year, r.fiscal_period): r for r in rows if r.metric == DILUTED_SHARES and r.value
    }
    scales = {
        key: scale
        for key, row in counts.items()
        for scale in SHARE_SCALES
        if key in implied and abs(implied[key] / (row.value * scale) - 1) <= SCALE_TOLERANCE
    }
    for key, row in counts.items():
        beside = [
            (counts[(year, key[1])].value * scales[(year, key[1])], scales[(year, key[1])])
            for year in (key[0] - 1, key[0] + 1)
            if key not in implied and (year, key[1]) in scales
        ]
        for count, scale in beside:
            if abs(row.value * scale / count - 1) <= NEIGHBOUR_TOLERANCE:
                scales[key] = scale
    if scales:
        warnings["share_count_rescaled"] = len(scales)
    return [
        replace(r, value=r.value * proved, unit_scale=proved)
        if r.metric == DILUTED_SHARES and (proved := scales.get((r.fiscal_year, r.fiscal_period)))
        else r
        for r in rows
    ]
