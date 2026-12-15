"""Retain normalized manual-check inputs for recent-check matching."""

import sqlalchemy as sa
from alembic import op

revision = "0006_manual_check_inputs"
down_revision = "0005_membership_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("partner_checks", sa.Column("inputs", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("partner_checks", "inputs")
