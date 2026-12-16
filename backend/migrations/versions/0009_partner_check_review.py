"""Store review text separately from the executed check."""

import sqlalchemy as sa
from alembic import op

revision = "0009_partner_check_review"
down_revision = "0008_bmf_dataset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "partner_check_reviews",
        sa.Column("check_id", sa.Integer(), sa.ForeignKey("partner_checks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("internal_reference", sa.String(120), nullable=True),
        sa.Column("note", sa.String(2000), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("partner_check_reviews")
