"""Persist the most recent successfully validated BMF dataset."""

import sqlalchemy as sa
from alembic import op

revision = "0008_bmf_dataset"
down_revision = "0007_manual_check_summary"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bmf_dataset",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("records", sa.JSON(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_bmf_dataset_singleton"),
    )


def downgrade() -> None:
    op.drop_table("bmf_dataset")
