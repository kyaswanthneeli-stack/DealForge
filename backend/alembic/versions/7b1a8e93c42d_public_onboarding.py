"""Add temporary demo workspaces and persistent usage counters."""

from alembic import op
import sqlalchemy as sa

revision = "7b1a8e93c42d"
down_revision = "c2a89a7230cc"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("workspaces", sa.Column("demo_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "usage_buckets",
        sa.Column("scope", sa.String(120), primary_key=True),
        sa.Column("period", sa.String(20), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("usage_buckets")
    op.drop_column("workspaces", "demo_expires_at")
