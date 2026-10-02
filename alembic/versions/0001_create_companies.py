"""create companies

Revision ID: 0001
Revises:
Create Date: 2026-10-03 03:44:06.986885

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # pgvector for chunk and risk-factor embeddings (TRD 3). TimescaleDB is already installed
    # by the timescaledb-ha image, so that statement is a no-op there; it keeps the migration
    # working on any Postgres that ships the extension.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")

    op.create_table(
        "companies",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("cik", sa.String(length=10), nullable=False),
        sa.Column("ticker", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("sector", sa.String(), nullable=True),
        sa.Column("industry", sa.String(), nullable=True),
        sa.Column("sic", sa.String(length=4), nullable=True),
        sa.Column("exchange", sa.String(), nullable=True),
        sa.Column("fiscal_year_end", sa.String(length=4), nullable=True),
        sa.Column("in_universe", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("cik ~ '^[0-9]{10}$'", name=op.f("ck_companies_cik_10_digits")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_companies")),
        sa.UniqueConstraint("cik", name=op.f("uq_companies_cik")),
        sa.UniqueConstraint("ticker", name=op.f("uq_companies_ticker")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("companies")
    # The extensions stay installed: they are database infrastructure, and dropping timescaledb
    # would destroy hypertables once later migrations create them.
