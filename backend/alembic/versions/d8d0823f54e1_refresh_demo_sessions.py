"""Expire pre-release demo workspaces, leaving real workspaces untouched."""

from alembic import op
import sqlalchemy as sa

revision = "d8d0823f54e1"
down_revision = "7b1a8e93c42d"
branch_labels = None
depends_on = None


def upgrade():
    # Demo sessions are ephemeral. Preserve records, but expire all old links and sessions.
    workspaces = sa.table("workspaces", sa.column("demo_expires_at", sa.DateTime()))
    op.execute(
        workspaces.update().where(workspaces.c.demo_expires_at > sa.func.now()).values(demo_expires_at=sa.func.now())
    )


def downgrade():
    # Expired sessions must not be reactivated by rollback.
    pass
