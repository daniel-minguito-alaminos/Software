"""Track active memberships and invalidate sessions on removal."""

import sqlalchemy as sa
from alembic import op

revision = "0005_membership_status"
down_revision = "0004_combined_partner_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("users", sa.Column("session_version", sa.Integer(), nullable=False, server_default=sa.text("0")))


def downgrade() -> None:
    op.drop_column("users", "session_version")
    op.drop_column("users", "is_active")
