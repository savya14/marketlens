"""One company end to end (spec xbrl-facts.md 4, 6, 7): Postgres, Redis, the SEC from fixtures."""

import json
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from marketlens.core.config import Settings
from marketlens.db.models import Company, Filing, FinancialFact, MetricResolved
from marketlens.db.session import create_engine, create_session_factory
from marketlens.ingestion.fiscal import fill_fiscal_periods
from marketlens.ingestion.xbrl import (
    UnknownCompanyError,
    UnlistedSplitError,
    flatten_company_facts,
    ingest_company_facts,
)
from tests.helpers import ROOT, SecFixtures

FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK0000019617.json"
USER_AGENT = "MarketLens tests@marketlens.test"


@pytest_asyncio.fixture(autouse=True)
async def clean_redis(redis_client: Redis) -> AsyncIterator[None]:
    yield


def served(sec_fixtures: SecFixtures) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == FACTS_URL, f"unexpected request: {request.url}"
        return httpx.Response(200, content=sec_fixtures.company_facts)

    return httpx.MockTransport(handle)


@pytest.fixture
def make_settings(migrated_database_url: str, redis_url: str, tmp_path: Path) -> Any:
    def make(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "database_url": migrated_database_url,
            "redis_url": redis_url,
            "sec_user_agent": USER_AGENT,
            "sec_max_rps": 10,
            "raw_data_dir": tmp_path / "raw",
            "concept_map_file": ROOT / "config" / "concept_map.yaml",
            "splits_file": ROOT / "config" / "splits.yaml",
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    return make


async def seed(database_url: str, sec_fixtures: SecFixtures) -> int:
    """JPMorgan and one `filings` row per 10-K and 10-Q of the fixture, with no label yet."""
    payload = json.loads(sec_fixtures.company_facts)
    ends: dict[str, list[date]] = {}
    meta: dict[str, tuple[str, date]] = {}
    for taxonomy, concepts in payload["facts"].items():
        for body in concepts.values():
            for rows in body["units"].values():
                for r in rows:
                    if r["form"] in ("10-K", "10-Q") and taxonomy == "us-gaap":
                        ends.setdefault(r["accn"], []).append(date.fromisoformat(r["end"]))
                        meta[r["accn"]] = (r["form"], date.fromisoformat(r["filed"]))
    engine = create_engine(database_url)
    try:
        async with create_session_factory(engine)() as session:
            company = Company(cik="0000019617", ticker="JPM", in_universe=True)
            session.add(company)
            await session.flush()
            for accession, (form, filed) in meta.items():
                session.add(
                    Filing(
                        company_id=company.id,
                        accession_no=accession,
                        form_type=form,
                        filing_date=filed,
                        filed_at=datetime(filed.year, filed.month, filed.day, 12, tzinfo=UTC),
                        period_of_report=max(ends[accession]),
                        primary_doc_url="https://www.sec.gov/Archives/x.htm",
                    )
                )
            await session.commit()
            return len(meta)
    finally:
        await engine.dispose()


async def rows(database_url: str, statement: str) -> list[tuple[Any, ...]]:
    engine = create_engine(database_url)
    try:
        async with engine.connect() as connection:
            return [tuple(r) for r in await connection.execute(text(statement))]
    finally:
        await engine.dispose()


METRICS = (
    "select metric, fiscal_year, fiscal_period, value, source_concept, source_accession,"
    " source_fact_ids, derivation, restated, period_start, period_end from metrics_resolved"
    " order by metric, fiscal_year, fiscal_period"
)


# --------------------------------------------------------------------------------------
# The whole run
# --------------------------------------------------------------------------------------


async def test_a_company_is_fetched_stored_labelled_and_resolved(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    filings = await seed(migrated_database_url, sec_fixtures)
    expected = flatten_company_facts(
        json.loads(sec_fixtures.company_facts), ended_on_or_after=date(2018, 1, 1)
    )

    result = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))

    assert result.stored.inserted == len(expected.facts) == result.facts_in_payload
    assert await rows(migrated_database_url, "select count(*) from financial_facts") == [
        (len(expected.facts),)
    ]
    labelled = await rows(
        migrated_database_url,
        "select count(*) from filings where fiscal_year is not null and fiscal_period is not null",
    )
    assert labelled == [(filings,)]
    assert result.fiscal.labelled_by_facts == filings and result.fiscal.unlabelled == 0
    assert (
        result.metric_rows > 0
        and result.metric_rows
        == (await rows(migrated_database_url, "select count(*) from metrics_resolved"))[0][0]
    )


async def test_net_income_gets_derived_fourth_quarters_and_reported_ones_for_the_rest(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))

    net = await rows(
        migrated_database_url,
        "select fiscal_year, fiscal_period, derivation, array_length(source_fact_ids, 1)"
        " from metrics_resolved where metric = 'net_income' order by 1, 2",
    )

    derivations = {(y, p): (d, n) for y, p, d, n in net}
    assert any(
        p == "Q4" and d == "fy_minus_9m" and n == 2 for (_, p), (d, n) in derivations.items()
    )
    assert all(d == "reported" and n == 1 for (_, p), (d, n) in derivations.items() if p != "Q4")
    eps_periods = {
        p
        for _, p in await rows(
            migrated_database_url,
            "select fiscal_year, fiscal_period from metrics_resolved where metric = 'eps_diluted'",
        )
    }
    assert "Q4" not in eps_periods  # per-share figures are never derived


async def test_a_second_run_changes_no_value(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    first = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))
    before_metrics = await rows(migrated_database_url, METRICS)
    before_filings = await rows(
        migrated_database_url,
        "select accession_no, fiscal_year, fiscal_period from filings order by 1",
    )

    second = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))

    assert second.stored.inserted == 0 and second.stored.updated == 0
    assert second.stored.unchanged == first.stored.inserted
    assert await rows(migrated_database_url, METRICS) == before_metrics
    assert (
        await rows(
            migrated_database_url,
            "select accession_no, fiscal_year, fiscal_period from filings order by 1",
        )
        == before_filings
    )
    assert second.fiscal.labelled_by_facts == 0 and second.metric_rows == first.metric_rows


async def test_the_result_is_json_ready_for_job_stats(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    await seed(migrated_database_url, sec_fixtures)

    result = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))

    stats = result.as_stats()
    assert json.loads(json.dumps(stats)) == stats
    assert stats["ticker"] == "JPM" and stats["stored"]["inserted"] == result.stored.inserted


async def test_an_unknown_ticker_is_an_error_before_any_request(make_settings: Any) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    with pytest.raises(UnknownCompanyError):
        await ingest_company_facts(make_settings(), "ZZZZ", transport=httpx.MockTransport(refuse))


async def test_a_failure_after_the_fetch_leaves_nothing_half_done(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    broken = tmp_path / "broken.yaml"
    broken.write_text("version: 1\nmetrics: {}\noverrides: {XX: {nope: {concepts: [us-gaap:A]}}}\n")

    with pytest.raises(Exception, match="unknown metrics"):
        await ingest_company_facts(
            make_settings(concept_map_file=broken), "JPM", transport=served(sec_fixtures)
        )

    assert await rows(migrated_database_url, "select count(*) from financial_facts") == [(0,)]
    assert await rows(
        migrated_database_url, "select count(*) from filings where fiscal_year is not null"
    ) == [(0,)]


# --------------------------------------------------------------------------------------
# The fill, by itself
# --------------------------------------------------------------------------------------


def tagged(year: str, period: str, year_end: str = "--12-31") -> bytes:

    def tag(name: str, content: str) -> str:
        return f'<ix:nonNumeric name="dei:{name}" contextRef="c">{content}</ix:nonNumeric>'

    return (
        "<html><body><div style='display:none'><ix:header>"
        + tag("DocumentFiscalYearFocus", year)
        + tag("DocumentFiscalPeriodFocus", period)
        + tag("CurrentFiscalYearEndDate", year_end)
        + "</ix:header></div></body></html>"
    ).encode()


async def add_filing(
    session: AsyncSession, company_id: int, accession: str, form: str, end: date, raw: Path | None
) -> Filing:
    filing = Filing(
        company_id=company_id,
        accession_no=accession,
        form_type=form,
        filing_date=end,
        filed_at=datetime(end.year, end.month, end.day, 12, tzinfo=UTC),
        period_of_report=end,
        primary_doc_url="https://www.sec.gov/Archives/x.htm",
        raw_path=None if raw is None else str(raw),
    )
    session.add(filing)
    await session.flush()
    return filing


async def test_cover_tags_label_a_filing_and_a_rejected_tag_falls_back_to_the_facts(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    company = Company(cik="0000019617", ticker="JPM", fiscal_year_end="1231")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "ok.htm").write_bytes(tagged("2024", "FY"))
    (tmp_path / "bad.htm").write_bytes(tagged("2024", "Q1"))  # a 10-K cannot be Q1
    good = await add_filing(
        db_session, company.id, "0000019617-25-000001", "10-K", date(2024, 12, 31), Path("ok.htm")
    )
    bad = await add_filing(
        db_session, company.id, "0000019617-25-000002", "10-K", date(2023, 12, 31), Path("bad.htm")
    )
    db_session.add(
        FinancialFact(
            company_id=company.id, taxonomy="us-gaap", concept="Assets", unit="USD",
            value=1, period_start=None, period_end=date(2023, 12, 31),
            accession_no=bad.accession_no, form="10-K", filed_on=date(2024, 2, 1),
            filing_fy=2023, filing_fp="FY",
        )
    )  # fmt: skip
    await db_session.flush()

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert (good.fiscal_year, good.fiscal_period) == (2024, "FY")
    assert (bad.fiscal_year, bad.fiscal_period) == (2023, "FY")
    assert result.labelled_by_tags == 1 and result.labelled_by_facts == 1
    assert result.rejected["fiscal_tag_mismatch"] == 1 and result.unlabelled == 0
    assert result.fiscal_year_end_mismatch == 0


async def test_an_untagged_10q_with_a_wrong_facts_label_is_repaired_from_its_10k(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    company = Company(cik="0000019617", ticker="NVDA")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "k.htm").write_bytes(tagged("2021", "FY", "--01-31"))
    await add_filing(
        db_session, company.id, "0000019617-21-000001", "10-K", date(2021, 1, 31), Path("k.htm")
    )
    quarter = await add_filing(
        db_session, company.id, "0000019617-20-000001", "10-Q", date(2020, 4, 26), None
    )
    db_session.add(
        FinancialFact(
            company_id=company.id, taxonomy="us-gaap", concept="Assets", unit="USD",
            value=1, period_start=None, period_end=date(2020, 4, 26),
            accession_no=quarter.accession_no, form="10-Q", filed_on=date(2020, 5, 21),
            filing_fy=2020, filing_fp="Q1",
        )
    )  # fmt: skip
    await db_session.flush()

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert (quarter.fiscal_year, quarter.fiscal_period) == (2021, "Q1")
    assert result.labelled_by_facts == 1 and result.repaired == 1


async def test_a_filing_with_no_tags_and_no_facts_stays_unlabelled_and_a_missing_file_is_counted(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    company = Company(cik="0000019617", ticker="JPM")
    db_session.add(company)
    await db_session.flush()
    gone = await add_filing(
        db_session, company.id, "0000019617-25-000003", "10-K", date(2024, 12, 31), Path("gone.htm")
    )
    never = await add_filing(
        db_session, company.id, "0000019617-25-000004", "10-Q", date(2024, 3, 31), None
    )

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert gone.fiscal_year is None and never.fiscal_year is None
    assert result.missing_document == 1 and result.unlabelled == 2


async def test_a_year_end_that_differs_from_the_companys_is_counted_not_applied(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    company = Company(cik="0000019617", ticker="AAPL", fiscal_year_end="0930")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "a.htm").write_bytes(tagged("2024", "FY", "--12-28"))
    await add_filing(
        db_session, company.id, "0000019617-25-000005", "10-K", date(2024, 12, 28), Path("a.htm")
    )

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert result.fiscal_year_end_mismatch == 1
    assert (await db_session.get(Company, company.id)) is not None
    assert (await db_session.scalars(select(Company.fiscal_year_end))).one() == "0930"


async def test_a_labelled_filing_is_left_alone(db_session: AsyncSession, tmp_path: Path) -> None:
    company = Company(cik="0000019617", ticker="JPM")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "x.htm").write_bytes(tagged("2024", "FY"))
    filing = await add_filing(
        db_session, company.id, "0000019617-25-000006", "10-K", date(2024, 12, 31), Path("x.htm")
    )
    filing.fiscal_year, filing.fiscal_period = 2023, "FY"
    await db_session.flush()

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert (filing.fiscal_year, filing.fiscal_period) == (2023, "FY")
    assert result.labelled_by_tags == 0
    count = (
        await db_session.execute(select(func.count()).select_from(MetricResolved))
    ).scalar_one()
    assert count == 0


async def test_a_52_53_week_year_end_is_not_a_mismatch_with_the_sec_value(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    # The SEC's fiscalYearEnd is the last year end's own MMDD (0926); the tag is this year's.
    company = Company(cik="0000320193", ticker="AAPL", fiscal_year_end="0926")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "a.htm").write_bytes(tagged("2025", "FY", "--09-27"))
    await add_filing(
        db_session, company.id, "0000320193-25-000079", "10-K", date(2025, 9, 27), Path("a.htm")
    )

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert result.labelled_by_tags == 1 and result.fiscal_year_end_mismatch == 0


async def test_a_10q_whose_own_cover_tags_are_wrong_is_repaired_from_its_10k(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    # NVIDIA's 10-Q for the quarter ended 2020-04-26 says fiscal 2020 in its tags; it is 2021.
    company = Company(cik="0000019617", ticker="NVDA")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "k.htm").write_bytes(tagged("2021", "FY", "--01-31"))
    (tmp_path / "q.htm").write_bytes(tagged("2020", "Q1", "1/31"))
    await add_filing(
        db_session, company.id, "0000019617-21-000001", "10-K", date(2021, 1, 31), Path("k.htm")
    )
    quarter = await add_filing(
        db_session, company.id, "0000019617-20-000001", "10-Q", date(2020, 4, 26), Path("q.htm")
    )

    result = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert (quarter.fiscal_year, quarter.fiscal_period) == (2021, "Q1")
    assert result.labelled_by_tags == 2 and result.repaired == 1


async def test_a_wrong_label_already_in_the_table_is_corrected_on_the_next_run(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    company = Company(cik="0000019617", ticker="GE")
    db_session.add(company)
    await db_session.flush()
    (tmp_path / "k.htm").write_bytes(tagged("2020", "FY"))
    await add_filing(
        db_session, company.id, "0000019617-21-000002", "10-K", date(2020, 12, 31), Path("k.htm")
    )
    quarter = await add_filing(
        db_session, company.id, "0000019617-20-000002", "10-Q", date(2020, 3, 31), None
    )
    quarter.fiscal_year, quarter.fiscal_period = 2019, "Q3"  # GE's 10-Q tagged itself 2019 Q3
    await db_session.flush()

    first = await fill_fiscal_periods(db_session, tmp_path, company.id)
    second = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert (quarter.fiscal_year, quarter.fiscal_period) == (2020, "Q1")
    assert first.repaired == 1 and second.repaired == 0


async def test_a_10k_that_names_its_year_unlike_the_company_does_is_corrected_with_its_10q(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    # TJX names the year to February 2019 fiscal 2019; one 10-K said 2018, and its 10-Q followed.
    company = Company(cik="0000109198", ticker="TJX")
    db_session.add(company)
    await db_session.flush()
    ends = [date(2018, 2, 3), date(2019, 2, 2), date(2020, 2, 1), date(2021, 1, 30)]
    years = [2018, 2018, 2020, 2021]
    annuals = []
    for i, (end, year) in enumerate(zip(ends, years, strict=True)):
        (tmp_path / f"k{i}.htm").write_bytes(tagged(str(year), "FY", "--01-31"))
        annuals.append(
            await add_filing(
                db_session, company.id, f"0000109198-{end.year % 100}-00000{i}", "10-K", end,
                Path(f"k{i}.htm"),
            )
        )  # fmt: skip
    (tmp_path / "q.htm").write_bytes(tagged("2018", "Q3", "--01-31"))
    quarter = await add_filing(
        db_session, company.id, "0000109198-18-000009", "10-Q", date(2018, 11, 3), Path("q.htm")
    )

    first = await fill_fiscal_periods(db_session, tmp_path, company.id)
    second = await fill_fiscal_periods(db_session, tmp_path, company.id)

    assert [(a.fiscal_year, a.fiscal_period) for a in annuals] == [
        (2018, "FY"), (2019, "FY"), (2020, "FY"), (2021, "FY"),
    ]  # fmt: skip
    assert (quarter.fiscal_year, quarter.fiscal_period) == (2019, "Q3")
    assert first.repaired == 2 and second.repaired == 0


async def test_a_split_in_the_table_moves_per_share_rows_and_records_its_factor(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))
    plain = await rows(
        migrated_database_url,
        "select metric, fiscal_year, fiscal_period, value, split_factor from metrics_resolved",
    )
    table = tmp_path / "splits.yaml"
    table.write_text("splits: [{ticker: JPM, ex_date: 2099-01-01, ratio: '2:1', accession: x}]")

    await ingest_company_facts(
        make_settings(splits_file=table), "JPM", transport=served(sec_fixtures)
    )

    split = await rows(
        migrated_database_url,
        "select metric, fiscal_year, fiscal_period, value, split_factor from metrics_resolved",
    )
    before = {(m, y, p): (v, f) for m, y, p, v, f in plain}
    after = {(m, y, p): (v, f) for m, y, p, v, f in split}
    assert before.keys() == after.keys() and before
    assert {f for _, f in before.values()} == {1}
    for key, (value, _) in before.items():
        if key[0] in ("eps_diluted", "dividends_per_share"):
            assert after[key] == (value / 2, 2)
        elif key[0] in ("diluted_shares", "shares_outstanding"):
            assert after[key] == (value * 2, 2)
        else:
            assert after[key] == (value, 1)
    assert {"eps_diluted", "revenue"} <= {key[0] for key in before}


async def test_a_company_whose_chosen_concept_changed_since_the_last_build_is_warned(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    first = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))
    cash = await rows(
        migrated_database_url,
        "select distinct source_concept from metrics_resolved where metric = 'shareholders_equity'",
    )
    assert first.warnings.get("concept_choice_changed", 0) == 0 and len(cash) == 1
    engine = create_engine(migrated_database_url)
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "update metrics_resolved set source_concept = 'us-gaap:Assets'"
                " where metric = 'shareholders_equity'"
            )
        )
    await engine.dispose()

    second = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))
    third = await ingest_company_facts(make_settings(), "JPM", transport=served(sec_fixtures))

    assert second.warnings["concept_choice_changed"] == 1
    assert third.warnings.get("concept_choice_changed", 0) == 0  # the rows now follow the choice


def with_a_split(sec_fixtures: SecFixtures) -> tuple[SecFixtures, date]:  # fixtures, refiled
    """The JPMorgan payload plus a later filing that prints every EPS again at half the value."""
    payload = json.loads(sec_fixtures.company_facts)
    latest = max(
        date.fromisoformat(r["filed"])
        for concepts in payload["facts"].values()
        for body in concepts.values()
        for rows in body["units"].values()
        for r in rows
    )
    refiled = latest + timedelta(days=30)
    for name in ("EarningsPerShareDiluted", "CommonStockDividendsPerShareDeclared"):
        if name not in payload["facts"]["us-gaap"]:
            continue
        rows = payload["facts"]["us-gaap"][name]["units"]["USD/shares"]
        rows.extend(
            {**r, "val": r["val"] / 2, "accn": "0000019617-29-000001", "filed": str(refiled)}
            for r in list(rows)
            if r["form"] in ("10-K", "10-Q")
        )
    return replace(sec_fixtures, company_facts=json.dumps(payload).encode()), refiled


async def test_a_split_missing_from_the_table_fails_the_run_and_stores_nothing(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    doctored, refiled = with_a_split(sec_fixtures)
    empty = tmp_path / "splits.yaml"
    empty.write_text("splits: []")

    with pytest.raises(UnlistedSplitError) as error:
        await ingest_company_facts(
            make_settings(splits_file=empty), "JPM", transport=served(doctored)
        )

    assert "JPM: split not in config/splits.yaml: 2x" in str(error.value)
    assert f"new basis first on {refiled}" in str(error.value)
    assert await rows(migrated_database_url, "select count(*) from financial_facts") == [(0,)]
    assert await rows(migrated_database_url, "select count(*) from metrics_resolved") == [(0,)]


async def test_the_same_split_in_the_table_lets_the_run_through(
    make_settings: Any, migrated_database_url: str, sec_fixtures: SecFixtures, tmp_path: Path
) -> None:
    await seed(migrated_database_url, sec_fixtures)
    doctored, refiled = with_a_split(sec_fixtures)
    listed = tmp_path / "splits.yaml"
    ex_date = refiled - timedelta(days=10)  # after every filing at the old basis
    listed.write_text(f"splits: [{{ticker: JPM, ex_date: {ex_date}, ratio: '2:1', accession: x}}]")

    result = await ingest_company_facts(
        make_settings(splits_file=listed), "JPM", transport=served(doctored)
    )

    assert result.metric_rows > 0
    assert (await rows(migrated_database_url, "select count(*) from financial_facts"))[0][0] > 0
