"""financial_facts, metrics_resolved, job_runs and the filings fiscal CHECKs

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-08 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FILINGS_CHECKS = {
    "ck_filings_fiscal_period_known": (
        "fiscal_period is null or fiscal_period in ('Q1', 'Q2', 'Q3', 'FY')"
    ),
    "ck_filings_fiscal_period_matches_form": (
        "fiscal_period is null or (form_type in ('10-K', '10-Q')"
        " and (form_type = '10-K') = (fiscal_period = 'FY'))"
    ),
    "ck_filings_fiscal_year_plausible": "fiscal_year is null or fiscal_year between 2000 and 2100",
}


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "financial_facts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("taxonomy", sa.String(), nullable=False),
        sa.Column("concept", sa.String(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("value", sa.Numeric(precision=30, scale=6), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("accession_no", sa.String(length=20), nullable=False),
        sa.Column("form", sa.String(), nullable=False),
        sa.Column("filed_on", sa.Date(), nullable=False),
        sa.Column("filing_fy", sa.Integer(), nullable=True),
        sa.Column("filing_fp", sa.String(), nullable=True),
        sa.Column("frame", sa.String(), nullable=True),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "accession_no ~ '^[0-9]{10}-[0-9]{2}-[0-9]{6}$'",
            name=op.f("ck_financial_facts_accession_no_format"),
        ),
        sa.CheckConstraint(
            "form in ('10-K', '10-Q', '10-K/A', '10-Q/A')",
            name=op.f("ck_financial_facts_form_known"),
        ),
        sa.CheckConstraint(
            "period_start is null or period_start <= period_end",
            name=op.f("ck_financial_facts_period_in_order"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f("fk_financial_facts_company_id_companies")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_financial_facts")),
        sa.UniqueConstraint(
            "company_id",
            "taxonomy",
            "concept",
            "unit",
            "period_start",
            "period_end",
            "accession_no",
            name=op.f("uq_financial_facts_company_id"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "ix_financial_facts_company_id_accession_no",
        "financial_facts",
        ["company_id", "accession_no"],
        unique=False,
    )

    op.create_table(
        "metrics_resolved",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("metric", sa.String(), nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("fiscal_period", sa.String(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(precision=30, scale=6), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("source_concept", sa.String(), nullable=False),
        sa.Column("source_accession", sa.String(length=20), nullable=False),
        sa.Column("source_fact_ids", postgresql.ARRAY(sa.BigInteger()), nullable=False),
        sa.Column("derivation", sa.String(), nullable=False),
        sa.Column("restated", sa.Boolean(), nullable=False),
        sa.Column("resolver_version", sa.String(), nullable=False),
        sa.Column(
            "resolved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "fiscal_period in ('Q1', 'Q2', 'Q3', 'Q4', 'FY')",
            name=op.f("ck_metrics_resolved_fiscal_period_known"),
        ),
        sa.CheckConstraint(
            "derivation in ('reported', 'ytd_difference', 'fy_minus_9m')",
            name=op.f("ck_metrics_resolved_derivation_known"),
        ),
        sa.CheckConstraint(
            "unit in ('USD', 'shares', 'USD/shares')", name=op.f("ck_metrics_resolved_unit_known")
        ),
        sa.CheckConstraint(
            "period_start is null or period_start <= period_end",
            name=op.f("ck_metrics_resolved_period_in_order"),
        ),
        sa.CheckConstraint(
            "cardinality(source_fact_ids) >= 1", name=op.f("ck_metrics_resolved_has_source")
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f("fk_metrics_resolved_company_id_companies")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metrics_resolved")),
        sa.UniqueConstraint(
            "company_id",
            "metric",
            "fiscal_year",
            "fiscal_period",
            name=op.f("uq_metrics_resolved_company_id"),
        ),
    )
    op.create_index(
        "ix_metrics_resolved_metric_fiscal_year_fiscal_period",
        "metrics_resolved",
        ["metric", "fiscal_year", "fiscal_period"],
        unique=False,
    )
    op.create_index(
        "ix_metrics_resolved_company_id_metric_period_end",
        "metrics_resolved",
        ["company_id", "metric", "period_end"],
        unique=False,
    )

    op.create_table(
        "job_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("job_type", sa.String(), nullable=False),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(), server_default="queued", nullable=False),
        sa.Column("attempt", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("celery_task_id", sa.String(), nullable=True),
        sa.CheckConstraint(
            "status in ('queued', 'running', 'succeeded', 'failed', 'skipped')",
            name=op.f("ck_job_runs_status_known"),
        ),
        sa.CheckConstraint(
            "error is null or status = 'failed'", name=op.f("ck_job_runs_error_only_when_failed")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_runs")),
    )
    op.create_index(
        "ix_job_runs_job_type_status_created_at",
        "job_runs",
        ["job_type", "status", "created_at"],
        unique=False,
    )

    for name, expression in FILINGS_CHECKS.items():
        op.create_check_constraint(op.f(name), "filings", expression)


def downgrade() -> None:
    """Downgrade schema."""
    for name in FILINGS_CHECKS:
        op.drop_constraint(op.f(name), "filings", type_="check")
    op.drop_index("ix_job_runs_job_type_status_created_at", table_name="job_runs")
    op.drop_table("job_runs")
    op.drop_index("ix_metrics_resolved_company_id_metric_period_end", table_name="metrics_resolved")
    op.drop_index(
        "ix_metrics_resolved_metric_fiscal_year_fiscal_period", table_name="metrics_resolved"
    )
    op.drop_table("metrics_resolved")
    op.drop_index("ix_financial_facts_company_id_accession_no", table_name="financial_facts")
    op.drop_table("financial_facts")
