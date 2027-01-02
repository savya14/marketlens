"""metrics_resolved: years summed from quarters, the scale of share counts, mixed years

Revision ID: 0008
Revises: 0007
Create Date: 2027-01-02 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DERIVATION_KNOWN = "ck_metrics_resolved_derivation_known"


def upgrade() -> None:
    """Upgrade schema. The values change only when a company's metrics are resolved again."""
    op.add_column(
        "metrics_resolved",
        sa.Column(
            "unit_scale", sa.Numeric(precision=20, scale=0), server_default="1", nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_metrics_resolved_unit_scale_positive"), "metrics_resolved", "unit_scale > 0"
    )
    op.add_column(
        "metrics_resolved",
        sa.Column("mixed_basis", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.drop_constraint(op.f(DERIVATION_KNOWN), "metrics_resolved", type_="check")
    op.create_check_constraint(
        op.f(DERIVATION_KNOWN),
        "metrics_resolved",
        "derivation in ('reported', 'ytd_difference', 'fy_minus_9m', 'sum_of_quarters')",
    )


def downgrade() -> None:
    """Downgrade schema. The years that were summed go, for the old rule does not know them."""
    op.execute("delete from metrics_resolved where derivation = 'sum_of_quarters'")
    op.drop_constraint(op.f(DERIVATION_KNOWN), "metrics_resolved", type_="check")
    op.create_check_constraint(
        op.f(DERIVATION_KNOWN),
        "metrics_resolved",
        "derivation in ('reported', 'ytd_difference', 'fy_minus_9m')",
    )
    op.drop_column("metrics_resolved", "mixed_basis")
    op.drop_constraint(
        op.f("ck_metrics_resolved_unit_scale_positive"), "metrics_resolved", type_="check"
    )
    op.drop_column("metrics_resolved", "unit_scale")
