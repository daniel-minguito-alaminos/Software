"""Preserve the summary recorded when a manual check ran."""

import sqlalchemy as sa
from alembic import op

revision = "0007_manual_check_summary"
down_revision = "0006_manual_check_inputs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("partner_checks", sa.Column("completion", sa.String(16), nullable=True))
    op.add_column("partner_checks", sa.Column("overall_result", sa.String(32), nullable=True))


def downgrade() -> None:
    op.drop_column("partner_checks", "overall_result")
    op.drop_column("partner_checks", "completion")
