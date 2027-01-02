"""The W3b tables and the filings fiscal CHECKs against the migrated schema (spec xbrl-facts.md 3).

CHECK constraints are covered here, not by the Alembic drift test, which does not compare them.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.db.models import Company, Filing, FinancialFact, JobRun, MetricResolved

ACCESSION = "0000320193-24-000123"


async def add_company(session: AsyncSession) -> int:
    company = Company(cik="0000320193", ticker="AAPL")
    session.add(company)
    await session.flush()
    return company.id


def fact(company_id: int, **overrides: Any) -> FinancialFact:
    values: dict[str, Any] = {
        "company_id": company_id,
        "taxonomy": "us-gaap",
        "concept": "Revenues",
        "unit": "USD",
        "value": Decimal("416161000000"),
        "period_start": date(2024, 9, 29),
        "period_end": date(2025, 9, 27),
        "accession_no": ACCESSION,
        "form": "10-K",
        "filed_on": date(2025, 10, 31),
    }
    values.update(overrides)
    return FinancialFact(**values)


def metric(company_id: int, **overrides: Any) -> MetricResolved:
    values: dict[str, Any] = {
        "company_id": company_id,
        "metric": "revenue",
        "fiscal_year": 2025,
        "fiscal_period": "FY",
        "period_start": date(2024, 9, 29),
        "period_end": date(2025, 9, 27),
        "value": Decimal("416161000000"),
        "unit": "USD",
        "source_concept": "us-gaap:Revenues",
        "source_accession": ACCESSION,
        "source_fact_ids": [1],
        "derivation": "reported",
        "restated": False,
        "resolver_version": "1",
    }
    values.update(overrides)
    return MetricResolved(**values)


def filing(company_id: int, **overrides: Any) -> Filing:
    values: dict[str, Any] = {
        "company_id": company_id,
        "accession_no": ACCESSION,
        "form_type": "10-K",
        "filing_date": date(2025, 10, 31),
        "filed_at": datetime(2025, 10, 31, 20, 30, tzinfo=UTC),
        "primary_doc_url": "https://www.sec.gov/Archives/x.htm",
        "fiscal_year": 2025,
        "fiscal_period": "FY",
    }
    values.update(overrides)
    return Filing(**values)


# --------------------------------------------------------------------------------------
# filings: the fiscal CHECKs
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("form", "period"),
    [("10-K", "FY"), ("10-Q", "Q1"), ("10-Q", "Q2"), ("10-Q", "Q3")],
)
async def test_the_filings_check_accepts_the_values_the_cover_tags_take(
    db_session: AsyncSession, form: str, period: str
) -> None:
    db_session.add(filing(await add_company(db_session), form_type=form, fiscal_period=period))

    await db_session.flush()


@pytest.mark.parametrize(
    ("overrides"),
    [
        {"fiscal_period": "Q4"},  # the tags never say Q4 (spec 7.3 maps it to FY)
        {"form_type": "10-K", "fiscal_period": "Q1"},
        {"form_type": "10-Q", "fiscal_period": "FY"},
        {"form_type": "8-K", "fiscal_period": "Q1"},
        {"fiscal_year": 1999},
        {"fiscal_year": 2101},
    ],
)
async def test_the_filings_check_rejects_what_the_tags_cannot_say(
    db_session: AsyncSession, overrides: dict[str, Any]
) -> None:
    db_session.add(filing(await add_company(db_session), **overrides))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_an_8k_may_have_no_fiscal_label(db_session: AsyncSession) -> None:
    db_session.add(
        filing(
            await add_company(db_session),
            form_type="8-K",
            fiscal_year=None,
            fiscal_period=None,
        )
    )

    await db_session.flush()


# --------------------------------------------------------------------------------------
# financial_facts
# --------------------------------------------------------------------------------------


async def test_a_fact_round_trips_with_exact_decimals(db_session: AsyncSession) -> None:
    row = fact(await add_company(db_session), value=Decimal("6.13"), unit="USD/shares")
    db_session.add(row)
    await db_session.flush()
    await db_session.refresh(row)

    assert row.value == Decimal("6.130000")
    assert row.ingested_at is not None and row.updated_at is None and row.frame is None


async def test_two_identical_instants_cannot_both_be_stored(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    instant = {"period_start": None, "concept": "Assets", "period_end": date(2025, 9, 27)}
    db_session.add(fact(company_id, **instant))
    await db_session.flush()
    db_session.add(fact(company_id, **instant))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_the_same_period_may_be_reported_by_several_filings(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    db_session.add(fact(company_id))
    db_session.add(fact(company_id, accession_no="0000320193-26-000010", form="10-Q"))

    await db_session.flush()


@pytest.mark.parametrize(
    "overrides",
    [
        {"accession_no": "320193-24-123"},
        {"form": "8-K"},
        {"period_start": date(2026, 1, 1)},  # after the end
    ],
)
async def test_fact_checks(db_session: AsyncSession, overrides: dict[str, Any]) -> None:
    db_session.add(fact(await add_company(db_session), **overrides))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_a_fact_needs_a_company(db_session: AsyncSession) -> None:
    db_session.add(fact(999_999))

    with pytest.raises(IntegrityError):
        await db_session.flush()


# --------------------------------------------------------------------------------------
# metrics_resolved
# --------------------------------------------------------------------------------------


async def test_a_metric_round_trips_and_is_unique_per_period(db_session: AsyncSession) -> None:
    company_id = await add_company(db_session)
    row = metric(company_id, source_fact_ids=[10, 11], derivation="fy_minus_9m")
    db_session.add(row)
    await db_session.flush()
    await db_session.refresh(row)
    assert row.source_fact_ids == [10, 11] and row.resolved_at is not None

    db_session.add(metric(company_id))
    with pytest.raises(IntegrityError):
        await db_session.flush()


@pytest.mark.parametrize(
    "overrides",
    [
        {"fiscal_period": "H1"},
        {"derivation": "guess"},
        {"unit": "EUR"},
        {"source_fact_ids": []},
        {"period_start": date(2026, 1, 1)},
        {"split_factor": Decimal(0)},
        {"split_factor": Decimal(-4)},
        {"unit_scale": Decimal(0)},
    ],
)
async def test_metric_checks(db_session: AsyncSession, overrides: dict[str, Any]) -> None:
    db_session.add(metric(await add_company(db_session), **overrides))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_a_metric_has_no_split_unless_it_says_so_and_keeps_a_reverse_split(
    db_session: AsyncSession,
) -> None:
    company_id = await add_company(db_session)
    plain = metric(company_id)
    reverse = metric(company_id, metric="eps_diluted", split_factor=Decimal("0.125"))
    db_session.add_all([plain, reverse])
    await db_session.flush()
    await db_session.refresh(plain)
    await db_session.refresh(reverse)

    assert (plain.split_factor, reverse.split_factor) == (Decimal(1), Decimal("0.125"))


async def test_a_metric_is_as_filed_and_adds_up_unless_it_says_so(
    db_session: AsyncSession,
) -> None:
    company_id = await add_company(db_session)
    plain = metric(company_id)
    other = metric(
        company_id,
        metric="diluted_shares",
        unit="shares",
        derivation="sum_of_quarters",
        unit_scale=Decimal(1_000_000),
        mixed_basis=True,
    )
    db_session.add_all([plain, other])
    await db_session.flush()
    await db_session.refresh(plain)
    await db_session.refresh(other)

    assert (plain.unit_scale, plain.mixed_basis) == (Decimal(1), False)
    assert (other.unit_scale, other.mixed_basis) == (Decimal(1_000_000), True)


async def test_a_stock_has_no_start(db_session: AsyncSession) -> None:
    db_session.add(metric(await add_company(db_session), metric="total_assets", period_start=None))

    await db_session.flush()


# --------------------------------------------------------------------------------------
# job_runs
# --------------------------------------------------------------------------------------


async def test_a_job_run_starts_queued_with_empty_params_and_stats(
    db_session: AsyncSession,
) -> None:
    run = JobRun(job_type="company_facts")
    db_session.add(run)
    await db_session.flush()
    await db_session.refresh(run)

    assert (run.status, run.attempt, run.params, run.stats) == ("queued", 0, {}, {})
    assert run.created_at is not None and run.started_at is None and run.error is None


async def test_an_error_belongs_to_a_failed_job(db_session: AsyncSession) -> None:
    db_session.add(JobRun(job_type="company_facts", status="failed", error="EdgarUnavailable: x"))
    await db_session.flush()
    db_session.add(JobRun(job_type="company_facts", status="running", error="EdgarUnavailable: x"))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_a_job_status_must_be_known(db_session: AsyncSession) -> None:
    db_session.add(JobRun(job_type="company_facts", status="stuck"))

    with pytest.raises(IntegrityError):
        await db_session.flush()
