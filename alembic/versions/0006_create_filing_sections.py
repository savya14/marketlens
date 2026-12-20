"""filing_sections, and filings.parse_status and item_statuses: what the Item parser found

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-20 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "filing_sections",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("filing_id", sa.BigInteger(), nullable=False),
        sa.Column("item_code", sa.String(), nullable=False),
        sa.Column("section_kind", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("parse_method", sa.String(), nullable=False),
        sa.Column("parse_confidence", sa.Float(), nullable=False),
        sa.CheckConstraint(
            "item_code in ('1', '1A', '7', '7A', '8', 'I.2', 'II.1A')",
            name=op.f("ck_filing_sections_item_code_known"),
        ),
        sa.CheckConstraint(
            "section_kind in ('business', 'risk_factors', 'mdna', 'market_risk', 'financials')",
            name=op.f("ck_filing_sections_section_kind_known"),
        ),
        sa.CheckConstraint(
            "parse_method in ('heading', 'section_title', 'llm_assisted')",
            name=op.f("ck_filing_sections_parse_method_known"),
        ),
        sa.CheckConstraint(
            "parse_confidence between 0.5 and 1",
            name=op.f("ck_filing_sections_parse_confidence_in_range"),
        ),
        sa.CheckConstraint(
            "char_start >= 0 and char_end > char_start",
            name=op.f("ck_filing_sections_offsets_in_order"),
        ),
        sa.CheckConstraint(
            "char_count = char_end - char_start",
            name=op.f("ck_filing_sections_char_count_matches_offsets"),
        ),
        sa.CheckConstraint(
            "char_count = length(text)", name=op.f("ck_filing_sections_char_count_matches_text")
        ),
        sa.ForeignKeyConstraint(
            ["filing_id"],
            ["filings.id"],
            name=op.f("fk_filing_sections_filing_id_filings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_filing_sections")),
        sa.UniqueConstraint("filing_id", "item_code", name=op.f("uq_filing_sections_filing_id")),
    )
    op.add_column("filings", sa.Column("parse_status", sa.String(), nullable=True))
    op.add_column(
        "filings",
        sa.Column("item_statuses", postgresql.JSONB(none_as_null=True), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_filings_parse_status_known"),
        "filings",
        "parse_status is null or parse_status in ('ok', 'partial', 'unsupported')",
    )
    op.create_check_constraint(
        op.f("ck_filings_parse_status_and_item_statuses_together"),
        "filings",
        "(parse_status is null) = (item_statuses is null)",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        op.f("ck_filings_parse_status_and_item_statuses_together"), "filings", type_="check"
    )
    op.drop_constraint(op.f("ck_filings_parse_status_known"), "filings", type_="check")
    op.drop_column("filings", "item_statuses")
    op.drop_column("filings", "parse_status")
    op.drop_table("filing_sections")
