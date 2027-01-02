"""Migration tests.

These are plain sync tests: alembic's env.py calls asyncio.run, which cannot run inside the
running loop of an async test.
"""

import asyncio
from collections.abc import Callable
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

MakeConfig = Callable[[str], Config]


def query(url: str, sql: str) -> list[tuple[Any, ...]]:
    async def run() -> list[tuple[Any, ...]]:
        engine = create_async_engine(url)
        try:
            async with engine.connect() as connection:
                return [tuple(row) for row in await connection.execute(text(sql))]
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_upgrade_creates_the_tables_at_revision_0008(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    command.upgrade(make_alembic_config(fresh_database_url), "head")

    for table in (
        "companies",
        "filings",
        "filing_sections",
        "financial_facts",
        "metrics_resolved",
        "job_runs",
    ):
        assert query(fresh_database_url, f"select to_regclass('public.{table}')") == [(table,)]
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0008",)]


def test_downgrading_0006_drops_the_sections_and_the_parse_columns_and_keeps_filings(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    parse_columns = (
        "select count(*) from information_schema.columns where table_name = 'filings'"
        " and column_name in ('parse_status', 'item_statuses')"
    )
    parse_checks = (
        "select count(*) from pg_constraint where conname like 'ck_filings_parse_status%'"
    )
    assert query(fresh_database_url, parse_columns) == [(2,)]
    assert query(fresh_database_url, parse_checks) == [(2,)]

    command.downgrade(config, "0005")

    assert query(fresh_database_url, "select to_regclass('public.filing_sections')") == [(None,)]
    assert query(fresh_database_url, "select to_regclass('public.filings')") == [("filings",)]
    assert query(fresh_database_url, parse_columns) == [(0,)]
    assert query(fresh_database_url, parse_checks) == [(0,)]
    command.upgrade(config, "head")  # and it can come back
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0008",)]


def test_downgrading_to_0003_drops_the_new_tables_and_the_fiscal_checks(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "0003")

    for table in ("financial_facts", "metrics_resolved", "job_runs"):
        assert query(fresh_database_url, f"select to_regclass('public.{table}')") == [(None,)]
    assert query(
        fresh_database_url,
        "select count(*) from pg_constraint where conname like 'ck_filings_fiscal_%'"
        " and conname <> 'ck_filings_fiscal_year_and_period_together'",
    ) == [(0,)]
    assert query(fresh_database_url, "select to_regclass('public.filings')") == [("filings",)]
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0003",)]


def test_0005_adds_a_positive_split_factor_that_downgrading_removes(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    assert query(
        fresh_database_url,
        "select column_default, is_nullable from information_schema.columns"
        " where table_name = 'metrics_resolved' and column_name = 'split_factor'",
    ) == [("'1'::numeric", "NO")]
    assert query(
        fresh_database_url,
        "select count(*) from pg_constraint"
        " where conname = 'ck_metrics_resolved_split_factor_positive'",
    ) == [(1,)]

    command.downgrade(config, "0004")

    assert query(
        fresh_database_url,
        "select count(*) from information_schema.columns"
        " where table_name = 'metrics_resolved' and column_name = 'split_factor'",
    ) == [(0,)]
    assert query(
        fresh_database_url,
        "select count(*) from pg_constraint"
        " where conname = 'ck_metrics_resolved_split_factor_positive'",
    ) == [(0,)]
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0004",)]
    command.upgrade(config, "head")  # and it can come back
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0008",)]


def test_0008_adds_the_scale_and_the_mark_that_downgrading_removes(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")
    columns = (
        "select column_name from information_schema.columns where table_name = 'metrics_resolved'"
        " and column_name in ('unit_scale', 'mixed_basis') order by 1"
    )
    derivations = (
        "select pg_get_constraintdef(oid) like '%sum_of_quarters%' from pg_constraint"
        " where conname = 'ck_metrics_resolved_derivation_known'"
    )
    assert query(fresh_database_url, columns) == [("mixed_basis",), ("unit_scale",)]
    assert query(fresh_database_url, derivations) == [(True,)]

    command.downgrade(config, "0007")

    assert query(fresh_database_url, columns) == []
    assert query(fresh_database_url, derivations) == [(False,)]
    command.upgrade(config, "head")  # and it can come back
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0008",)]


def test_downgrading_to_0002_drops_the_error_column_and_keeps_filings(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "0002")

    columns = query(
        fresh_database_url,
        "select column_name from information_schema.columns where table_name = 'filings'",
    )
    assert ("error",) not in columns
    assert ("status",) in columns
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0002",)]
    assert query(
        fresh_database_url,
        "select count(*) from pg_constraint where conname = 'ck_filings_error_only_when_failed'",
    ) == [(0,)]


def test_downgrading_to_0001_drops_filings_and_keeps_companies(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "0001")

    assert query(fresh_database_url, "select to_regclass('public.filings')") == [(None,)]
    assert query(fresh_database_url, "select to_regclass('public.companies')") == [("companies",)]
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0001",)]


def test_pgvector_is_0_8_or_later_after_upgrade(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    # TRD section 11: iterative index scans for filtered vector search need pgvector 0.8+.
    command.upgrade(make_alembic_config(fresh_database_url), "head")

    ((version,),) = query(
        fresh_database_url, "select extversion from pg_extension where extname = 'vector'"
    )
    assert tuple(int(part) for part in version.split(".")) >= (0, 8)


def test_timescaledb_is_installed_after_upgrade(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    command.upgrade(make_alembic_config(fresh_database_url), "head")

    assert query(fresh_database_url, "select 1 from pg_extension where extname = 'timescaledb'")


def test_downgrade_to_base_drops_companies(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "base")

    assert query(fresh_database_url, "select to_regclass('public.companies')") == [(None,)]
    assert query(fresh_database_url, "select count(*) from alembic_version") == [(0,)]


def test_upgrade_downgrade_upgrade_is_repeatable(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    # The extensions survive the downgrade, so the second upgrade proves CREATE EXTENSION is
    # idempotent.
    config = make_alembic_config(fresh_database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    assert query(fresh_database_url, "select to_regclass('public.companies')") == [("companies",)]


def test_there_is_a_single_migration_head(make_alembic_config: MakeConfig) -> None:
    script = ScriptDirectory.from_config(make_alembic_config("postgresql+asyncpg://unused"))

    assert len(script.get_heads()) == 1


def test_models_match_migrations(database_url: str, make_alembic_config: MakeConfig) -> None:
    """Drift check: fails when a model changed without a migration, or the reverse.

    `command.check` is `alembic check`; it raises AutogenerateDiffsDetected and lists the
    differences. Autogenerate does not diff CHECK constraints; those are covered by
    test_company_model.py and test_filing_model.py running against the migrated schema.
    """
    command.check(make_alembic_config(database_url))


def test_0007_adds_the_paragraph_starts_that_downgrading_removes(
    fresh_database_url: str, make_alembic_config: MakeConfig
) -> None:
    config = make_alembic_config(fresh_database_url)
    column = (
        "select udt_name, is_nullable from information_schema.columns"
        " where table_name = 'filing_sections' and column_name = 'paragraph_starts'"
    )
    command.upgrade(config, "head")
    assert query(fresh_database_url, column) == [("_int4", "YES")]

    command.downgrade(config, "0006")

    assert query(fresh_database_url, column) == []
    assert query(fresh_database_url, "select to_regclass('public.filing_sections')") == [
        ("filing_sections",)
    ]
    command.upgrade(config, "head")  # and it can come back
    assert query(fresh_database_url, "select version_num from alembic_version") == [("0008",)]
