"""metrics_resolved.split_factor: the share basis a value was moved to

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-09 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "metrics_resolved",
        sa.Column(
            "split_factor",
            sa.Numeric(precision=20, scale=10),
            server_default="1",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_metrics_resolved_split_factor_positive"), "metrics_resolved", "split_factor > 0"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        op.f("ck_metrics_resolved_split_factor_positive"), "metrics_resolved", type_="check"
    )
    op.drop_column("metrics_resolved", "split_factor")
