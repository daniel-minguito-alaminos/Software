"""Persist combined checks and their source results."""

import sqlalchemy as sa
from alembic import op

revision = "0004_combined_partner_checks"
down_revision = "c41e7e4ac528"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "combined_partner_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("completion", sa.String(16), nullable=False),
        sa.Column("overall_result", sa.String(32), nullable=False),
    )
    op.create_index(
        "ix_combined_partner_checks_org_checked_at",
        "combined_partner_checks",
        ["organization_id", "checked_at"],
    )
    op.create_table(
        "combined_partner_check_sources",
        sa.Column(
            "check_id", sa.Uuid(), sa.ForeignKey("combined_partner_checks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("source", sa.String(32), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("finding", sa.String(32), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("combined_partner_check_sources")
    op.drop_index("ix_combined_partner_checks_org_checked_at", table_name="combined_partner_checks")
    op.drop_table("combined_partner_checks")
