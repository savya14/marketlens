"""filing_sections.paragraph_starts: where the lines of a section start

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-20 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Existing rows stay NULL until `make parse-sections ARGS="--all"`."""
    op.add_column(
        "filing_sections",
        sa.Column("paragraph_starts", postgresql.ARRAY(sa.Integer()), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_filing_sections_paragraph_starts_from_zero"),
        "filing_sections",
        "paragraph_starts[1] = 0",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        op.f("ck_filing_sections_paragraph_starts_from_zero"), "filing_sections", type_="check"
    )
    op.drop_column("filing_sections", "paragraph_starts")
