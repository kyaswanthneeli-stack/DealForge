"""Track the original quota reservation period and refund recorded failures."""

from collections import defaultdict

from alembic import op
import sqlalchemy as sa

revision = "8f9b0c7d4a21"
down_revision = "d8d0823f54e1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("workflow_runs", sa.Column("quota_day", sa.String(10), nullable=True))
    db = op.get_bind()
    runs = sa.table(
        "workflow_runs",
        sa.column("id", sa.Integer),
        sa.column("deal_id", sa.Integer),
        sa.column("status", sa.String),
        sa.column("started_at", sa.DateTime(timezone=True)),
        sa.column("quota_day", sa.String),
    )
    deals = sa.table("deals", sa.column("id", sa.Integer), sa.column("workspace_id", sa.Integer))
    buckets = sa.table(
        "usage_buckets", sa.column("scope", sa.String), sa.column("period", sa.String), sa.column("count", sa.Integer)
    )
    groups = defaultdict(list)
    for row in db.execute(
        sa.select(runs.c.id, runs.c.status, runs.c.started_at, deals.c.workspace_id).select_from(
            runs.join(deals, runs.c.deal_id == deals.c.id)
        )
    ):
        groups[row.workspace_id, row.started_at.strftime("%Y-%m-%d")].append(row)
    for (workspace_id, day), records in groups.items():
        scope = f"ai:workspace:{workspace_id}"
        count = db.scalar(sa.select(buckets.c.count).where(buckets.c.scope == scope, buckets.c.period == day))
        # Only backfill periods whose existing counters match recorded executions.
        # Older unmetered runs cannot safely be assumed to have consumed quota.
        if count != len(records):
            continue
        failed = sum(row.status == "Failed" for row in records)
        if failed:
            for key, period in (("ai:global:month", day[:7]), ("ai:global:day", day), (scope, day)):
                db.execute(
                    buckets.update()
                    .where(buckets.c.scope == key, buckets.c.period == period, buckets.c.count >= failed)
                    .values(count=buckets.c.count - failed)
                )
        active = [row.id for row in records if row.status in ("Queued", "Running")]
        if active:
            db.execute(runs.update().where(runs.c.id.in_(active)).values(quota_day=day))


def downgrade():
    op.drop_column("workflow_runs", "quota_day")
