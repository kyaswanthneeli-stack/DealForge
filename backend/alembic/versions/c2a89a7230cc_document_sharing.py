"""Add explicit client document sharing."""

from alembic import op
import sqlalchemy as sa

revision = "c2a89a7230cc"
down_revision = "5c08ab096aa4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("share_with_client", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("documents", "share_with_client")
