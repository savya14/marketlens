"""add filings.error

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-03 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("filings", sa.Column("error", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_filings_error_only_when_failed"),
        "filings",
        "error is null or status = 'failed'",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_filings_error_only_when_failed"), "filings", type_="check")
    op.drop_column("filings", "error")
