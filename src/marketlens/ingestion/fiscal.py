"""Fiscal year and period of a filing, from its cover page or its facts (spec xbrl-facts.md 7).

The pure parts: `read_cover_tags` reads the dei tags of an inline XBRL document, `fiscal_label`
validates them for a form, `label_from_facts` is the fallback that takes the most common label of a
filing's `companyfacts` rows (the SEC's `fy` and `fp` label the filing, so they are right here and
wrong for a period), and `nominal_year_end` turns a 52/53-week year end into its month end.
`fill_fiscal_periods` is the database part: tags first, then the facts, then the repair.
"""

import calendar
import html
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, Filing, FinancialFact

TAG_READ_BYTES = 4_000_000  # every tag that exists was inside the first 4 MB of 1,541 documents
MIN_FISCAL_YEAR = 2000
MAX_YEAR_DISTANCE = 1  # |fiscal_year - year of the period end| (spec 7.3, rule 3)
NOMINAL_DAYS_BEFORE = 6  # a year end this many days before a month end, or
NOMINAL_DAYS_AFTER = 4  # this many after one, is that month's end (7.5)

_TAG_NAMES = (
    "DocumentType",
    "DocumentFiscalYearFocus",
    "DocumentFiscalPeriodFocus",
    "CurrentFiscalYearEndDate",
)
_TAGS = {
    name: re.compile(
        rb"<ix:non(?:numeric|fraction)\b[^>]*?\bname\s*=\s*[\"']dei:"
        + name.encode()
        + rb"[\"'][^>]*>"
        rb"(.*?)</ix:non(?:numeric|fraction)>",
        re.DOTALL | re.IGNORECASE,
    )
    for name in _TAG_NAMES
}
_MARKUP = re.compile(r"<[^>]+>")
_MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}


class CoverTags(NamedTuple):
    """The cover-page tags that matter, as read; None where the document has no such tag."""

    document_type: str | None
    fiscal_year: int | None
    fiscal_period: str | None
    year_end: tuple[int, int] | None  # (month, day) of CurrentFiscalYearEndDate


class FiscalLabel(NamedTuple):
    fiscal_year: int
    fiscal_period: str  # Q1, Q2, Q3 or FY


class LabelResult(NamedTuple):
    """A label, or why there is none (a short code for the job's counters)."""

    label: FiscalLabel | None
    reason: str | None


def read_cover_tags(document: bytes) -> CoverTags:
    """The cover-page dei tags of an inline XBRL document (spec 7.2).

    They sit in the hidden `ix:header`, which `visible_text` drops, so the raw bytes of the first
    `TAG_READ_BYTES` are searched. A tag's content has its markup removed, entities decoded and
    spaces collapsed. A document without the tags (before inline XBRL) gives all None.
    """
    head = document[:TAG_READ_BYTES]
    found = {name: _tag_text(head, name) for name in _TAG_NAMES}
    year = found["DocumentFiscalYearFocus"]
    period = found["DocumentFiscalPeriodFocus"]
    year_end = found["CurrentFiscalYearEndDate"]
    return CoverTags(
        document_type=found["DocumentType"],
        fiscal_year=int(year) if year is not None and re.fullmatch(r"\d{4}", year) else None,
        fiscal_period=period.upper() if period else None,
        year_end=parse_year_end(year_end) if year_end else None,
    )


def _tag_text(head: bytes, name: str) -> str | None:
    match = _TAGS[name].search(head)
    if match is None:
        return None
    text = html.unescape(_MARKUP.sub("", match.group(1).decode("utf-8", errors="replace")))
    text = " ".join(text.replace("\xa0", " ").split())
    return text or None


def parse_year_end(text: str) -> tuple[int, int] | None:
    """(month, day) from the four ways filers print CurrentFiscalYearEndDate (spec 7.1), else None.

    "--12-31", "12/31" or "8/31", "12-27", and a month name and day ("December 31"). A month or
    day that does not exist (13/45, "February 30") is None, never an exception.
    """
    text = text.strip()
    month_day: tuple[int, int] | None = None
    if match := re.fullmatch(r"(?:--)?(\d{1,2})[/-](\d{1,2})", text):
        month_day = int(match[1]), int(match[2])
    elif match := re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2})", text):
        month = _MONTHS.get(match[1].lower())
        month_day = (month, int(match[2])) if month else None
    if month_day is None:
        return None
    month, day = month_day
    if not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(2000, month)[1]:
        return None
    return month, day


def nominal_year_end(year_end: tuple[int, int]) -> str:
    """The "MMDD" month end a 52/53-week year end stands for; any other date as given (spec 7.5).

    Dates from `NOMINAL_DAYS_BEFORE` days before a month end to `NOMINAL_DAYS_AFTER` after it
    count as that month's end: 9/24 and 9/30 are "0930", 9/3 is "0831", 1/3 is "1231".
    """
    month, day = year_end
    last = calendar.monthrange(2001, month)[1]
    if day >= last - NOMINAL_DAYS_BEFORE:
        return f"{month:02d}{last:02d}"
    if day <= NOMINAL_DAYS_AFTER:
        previous = 12 if month == 1 else month - 1
        return f"{previous:02d}{calendar.monthrange(2001, previous)[1]:02d}"
    return f"{month:02d}{day:02d}"


def fiscal_label(
    form_type: str,
    period_of_report: date | None,
    fiscal_year: int | None,
    fiscal_period: str | None,
) -> LabelResult:
    """Accept a filing's fiscal year and period or say why not (spec 7.3).

    Both must be present or neither. A 10-K is `FY` (a `Q4` is mapped to it); a 10-Q is `Q1`, `Q2`
    or `Q3`; any other form has no label. The year must be plausible and within
    `MAX_YEAR_DISTANCE` of the year of the period end.
    """
    if fiscal_year is None and fiscal_period is None:
        return LabelResult(None, "no_label")
    if fiscal_year is None or fiscal_period is None:
        return LabelResult(None, "half_label")
    if form_type == "10-K" and fiscal_period in ("FY", "Q4"):
        period = "FY"
    elif form_type == "10-Q" and fiscal_period in ("Q1", "Q2", "Q3"):
        period = fiscal_period
    elif form_type in ("10-K", "10-Q"):
        return LabelResult(None, "fiscal_tag_mismatch")
    else:
        return LabelResult(None, "form_has_no_label")
    if not MIN_FISCAL_YEAR <= fiscal_year <= 2100:
        return LabelResult(None, "fiscal_year_implausible")
    if (
        period_of_report is not None
        and abs(fiscal_year - period_of_report.year) > MAX_YEAR_DISTANCE
    ):
        return LabelResult(None, "fiscal_year_far_from_period")
    return LabelResult(FiscalLabel(fiscal_year, period), None)


def label_from_facts(
    form_type: str,
    period_of_report: date | None,
    rows: Iterable[tuple[int | None, str | None]],
) -> LabelResult:
    """The label a filing's own facts give: the most common (fy, fp) pair, validated (spec 7.4).

    `rows` are the `(filing_fy, filing_fp)` of the filing's `financial_facts`. A tie goes to the
    later fiscal year. Rows without both values do not vote.
    """
    votes = Counter((fy, fp) for fy, fp in rows if fy is not None and fp is not None)
    if not votes:
        return LabelResult(None, "no_facts")
    (year, period), _ = max(votes.items(), key=lambda item: (item[1], item[0][0]))
    return fiscal_label(form_type, period_of_report, year, period)


# --------------------------------------------------------------------------------------
# Repairing the facts' labels of untagged 10-Qs (spec 7.4, found building S5)
# --------------------------------------------------------------------------------------

MONTH_DAYS = 30.44
MIN_ANNUALS_FOR_CONVENTION = 3  # 10-Ks needed before the year-naming convention is trusted
_QUARTER_BY_MONTHS_BEFORE_YEAR_END = {9: "Q1", 6: "Q2", 3: "Q3"}
_QUARTER_BY_MONTHS_AFTER_YEAR_START = {3: "Q1", 6: "Q2", 9: "Q3"}


class LabelledFiling(NamedTuple):
    """A 10-K or 10-Q of one company with the label it has."""

    accession_no: str
    form_type: str
    period_of_report: date | None
    label: FiscalLabel | None


def repair_quarter_labels(filings: Iterable[LabelledFiling]) -> dict[str, FiscalLabel]:
    """The label to use instead of the one a 10-K or 10-Q has, where the dates disagree (7.4).

    Labels can be wrong at the source. The SEC derives `fy` and `fp` itself for a filing without
    inline XBRL, and gets some wrong: NVIDIA's 10-Qs for the first and second quarters of fiscal
    2021 (periods ending 2020-04-26 and 2020-07-26) are labelled fiscal 2020, the same as the year
    before. And filers tag their own covers wrongly: the same two NVIDIA filings say fiscal 2020 in
    their tags, and GE's 10-Q for the first quarter of 2020 says 2019 Q3. Dates are the stronger
    evidence.

    A 10-K is checked first (`_annual_repairs`). Then a 10-Q's year is the year of the next 10-K,
    or of the previous one plus one, and its quarter is how many months it ends before that year's
    end (9, 6 or 3) or after the previous one's (3, 6 or 9); where a neighbouring 10-K gives an
    answer and the 10-Q's label differs, the answer replaces it. The 10-Qs read the 10-Ks as
    already repaired.
    """
    filings = list(filings)
    repaired = _annual_repairs(filings)
    annual = sorted(
        (
            f._replace(label=repaired.get(f.accession_no, f.label))
            for f in filings
            if f.form_type == "10-K" and f.label and f.period_of_report
        ),
        key=lambda f: f.period_of_report or date.min,
    )
    for filing in filings:
        end = filing.period_of_report
        if filing.form_type != "10-Q" or end is None:
            continue
        after = next((a for a in annual if a.period_of_report and a.period_of_report > end), None)
        before = next(
            (a for a in reversed(annual) if a.period_of_report and a.period_of_report < end), None
        )
        label = _label_from_neighbour(end, after, before)
        if label is not None and label != filing.label:
            repaired[filing.accession_no] = label
    return repaired


def nominal_year(end: date) -> int:
    """The calendar year of the month end a period end stands for (1 January 2022 is 2021)."""
    month_end = nominal_year_end((end.month, end.day))
    return end.year - 1 if end.month == 1 and month_end.startswith("12") else end.year


def _annual_repairs(filings: Sequence[LabelledFiling]) -> dict[str, FiscalLabel]:
    """The labels of 10-Ks that differ from their own company's naming convention.

    Companies name a fiscal year by the year it ends in (Walmart, TJX: the year to January 2019
    is fiscal 2019) or by the year it starts in (Home Depot, Target: the same year is fiscal
    2018), so no fixed rule works. The convention is the offset between the label and the nominal
    year of the period end that most of the company's 10-Ks show, taken only when more than half
    of at least `MIN_ANNUALS_FOR_CONVENTION` agree. A 10-K that shows another offset gets the
    label that offset gives. A company that really changes its convention is therefore read as
    wrong in its minority years.
    """
    annual = [f for f in filings if f.form_type == "10-K" and f.label and f.period_of_report]
    offsets = Counter(
        f.label.fiscal_year - nominal_year(f.period_of_report)
        for f in annual
        if f.label and f.period_of_report
    )
    if sum(offsets.values()) < MIN_ANNUALS_FOR_CONVENTION:
        return {}
    offset, votes = offsets.most_common(1)[0]
    if votes * 2 <= sum(offsets.values()):
        return {}
    repaired = {}
    for f in annual:
        if f.label is None or f.period_of_report is None:
            continue
        year = nominal_year(f.period_of_report) + offset
        if f.label.fiscal_year != year:
            repaired[f.accession_no] = FiscalLabel(year, "FY")
    return repaired


def _label_from_neighbour(
    end: date, after: LabelledFiling | None, before: LabelledFiling | None
) -> FiscalLabel | None:
    if after is not None and after.label and after.period_of_report:
        months = round((after.period_of_report - end).days / MONTH_DAYS)
        period = _QUARTER_BY_MONTHS_BEFORE_YEAR_END.get(months)
        return FiscalLabel(after.label.fiscal_year, period) if period else None
    if before is not None and before.label and before.period_of_report:
        months = round((end - before.period_of_report).days / MONTH_DAYS)
        period = _QUARTER_BY_MONTHS_AFTER_YEAR_START.get(months)
        return FiscalLabel(before.label.fiscal_year + 1, period) if period else None
    return None


# --------------------------------------------------------------------------------------
# The fill (spec 7.6): the database part
# --------------------------------------------------------------------------------------


@dataclass
class FillResult:
    """What one company's fill did; it goes into `job_runs.stats`."""

    labelled_by_tags: int = 0
    labelled_by_facts: int = 0
    repaired: int = 0
    unlabelled: int = 0
    missing_document: int = 0
    rejected: Counter[str] = field(default_factory=Counter)
    fiscal_year_end_mismatch: int = 0


def read_document_head(path: Path) -> bytes | None:
    """The first `TAG_READ_BYTES` of a downloaded document, or None if the file is missing."""
    try:
        with path.open("rb") as handle:
            return handle.read(TAG_READ_BYTES)
    except FileNotFoundError:
        return None


async def fill_fiscal_periods(
    session: AsyncSession, raw_data_dir: Path, company_id: int
) -> FillResult:
    """Set `fiscal_year` and `fiscal_period` on a company's 10-Ks and 10-Qs (spec 7).

    First the cover tags of each document that has no label yet (7.2, 7.3); then, for those the
    tags did not label, the most common label of their facts (7.4); then the 10-Qs labelled from
    facts are repaired from their neighbouring 10-Ks. The caller owns the transaction. A filing
    that stays unlabelled is counted, not failed.
    """
    company = await session.get(Company, company_id)
    rows = (
        await session.scalars(
            select(Filing)
            .where(Filing.company_id == company_id, Filing.form_type.in_(("10-K", "10-Q")))
            .order_by(Filing.period_of_report, Filing.filing_date)
        )
    ).all()
    result = FillResult()
    pending: list[Filing] = []
    for filing in rows:
        if filing.fiscal_year is not None:
            continue
        document = read_document_head(raw_data_dir / filing.raw_path) if filing.raw_path else None
        if filing.raw_path and document is None:
            result.missing_document += 1
        tags = read_cover_tags(document) if document is not None else None
        label = None
        if tags is not None:
            label, reason = fiscal_label(
                filing.form_type, filing.period_of_report, tags.fiscal_year, tags.fiscal_period
            )
            if reason not in (None, "no_label"):
                result.rejected[reason or ""] += 1
        if label is not None:
            filing.fiscal_year, filing.fiscal_period = label
            result.labelled_by_tags += 1
            if tags is not None:
                result.fiscal_year_end_mismatch += _year_end_mismatch(company, tags)
        else:
            pending.append(filing)
    await _label_from_facts(session, company_id, pending, result)
    _repair(rows, result)
    result.unlabelled = sum(1 for f in rows if f.fiscal_year is None)
    await session.flush()
    return result


def _year_end_mismatch(company: Company | None, tags: CoverTags) -> int:
    """1 if the tag's year end and the company's differ in nominal month end (spec 7.5).

    The SEC's `fiscalYearEnd` is the last year end's own MMDD ("0926" for Apple, "1227" for Intel),
    so both sides are reduced to the nominal month end before they are compared.
    """
    stored = None if company is None else company.fiscal_year_end
    if stored is None or tags.year_end is None or len(stored) != 4 or not stored.isdigit():
        return 0
    return int(
        nominal_year_end(tags.year_end) != nominal_year_end((int(stored[:2]), int(stored[2:])))
    )


async def _label_from_facts(
    session: AsyncSession,
    company_id: int,
    pending: list[Filing],
    result: FillResult,
) -> None:
    if not pending:
        return
    votes: dict[str, list[tuple[int | None, str | None]]] = {}
    found = await session.execute(
        select(FinancialFact.accession_no, FinancialFact.filing_fy, FinancialFact.filing_fp).where(
            FinancialFact.company_id == company_id,
            FinancialFact.accession_no.in_([f.accession_no for f in pending]),
        )
    )
    for accession, year, period in found:
        votes.setdefault(accession, []).append((year, period))
    for filing in pending:
        label, reason = label_from_facts(
            filing.form_type, filing.period_of_report, votes.get(filing.accession_no, [])
        )
        if label is None:
            result.rejected[reason or ""] += 1
            continue
        filing.fiscal_year, filing.fiscal_period = label
        result.labelled_by_facts += 1


def _repair(rows: Sequence[Filing], result: FillResult) -> None:
    """Replace the label of any 10-K or 10-Q whose dates disagree (see `repair_quarter_labels`)."""
    labelled = [
        LabelledFiling(
            f.accession_no,
            f.form_type,
            f.period_of_report,
            FiscalLabel(f.fiscal_year, f.fiscal_period)
            if f.fiscal_year is not None and f.fiscal_period is not None
            else None,
        )
        for f in rows
    ]
    fixed = repair_quarter_labels(labelled)
    for filing in rows:
        label = fixed.get(filing.accession_no)
        if label is not None:
            filing.fiscal_year, filing.fiscal_period = label
            result.repaired += 1
