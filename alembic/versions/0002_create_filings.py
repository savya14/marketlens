"""create filings

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-03 18:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "filings",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("accession_no", sa.String(length=20), nullable=False),
        sa.Column("form_type", sa.String(), nullable=False),
        sa.Column("filing_date", sa.Date(), nullable=False),
        sa.Column("filed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_of_report", sa.Date(), nullable=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=True),
        sa.Column("fiscal_period", sa.String(), nullable=True),
        sa.Column("primary_doc_url", sa.String(), nullable=False),
        sa.Column("raw_path", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default=sa.text("'discovered'"), nullable=False),
        sa.Column("parser_version", sa.String(), nullable=True),
        sa.Column("parsed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "accession_no ~ '^[0-9]{10}-[0-9]{2}-[0-9]{6}$'",
            name=op.f("ck_filings_accession_no_format"),
        ),
        sa.CheckConstraint(
            "status in ('discovered', 'downloaded', 'parsed', 'indexed', 'failed')",
            name=op.f("ck_filings_status_known"),
        ),
        sa.CheckConstraint(
            "(fiscal_year is null) = (fiscal_period is null)",
            name=op.f("ck_filings_fiscal_year_and_period_together"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f("fk_filings_company_id_companies")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_filings")),
        sa.UniqueConstraint("accession_no", name=op.f("uq_filings_accession_no")),
    )
    op.create_index(
        "ix_filings_company_id_form_type_fiscal_year",
        "filings",
        ["company_id", "form_type", "fiscal_year"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_filings_company_id_form_type_fiscal_year", table_name="filings")
    op.drop_table("filings")
