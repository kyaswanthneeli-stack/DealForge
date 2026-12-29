"""Persistent, atomic budget accounting shared by all application workers."""

import hashlib
import hmac
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .config import settings
from .models import Deal, UsageBucket, WorkflowRun, Workspace, now


def scope_key(value: str) -> str:
    return hmac.new(settings().jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def period_keys() -> tuple[str, str, str]:
    current = now()
    return current.strftime("%Y-%m-%dT%H"), current.strftime("%Y-%m-%d"), current.strftime("%Y-%m")


def consume(db: Session, scope: str, period: str, limit: int, message: str, amount: int = 1):
    if limit < amount:
        raise HTTPException(429, message)
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    stmt = insert(UsageBucket).values(scope=scope, period=period, count=amount)
    stmt = stmt.on_conflict_do_update(
        index_elements=[UsageBucket.scope, UsageBucket.period],
        set_={"count": UsageBucket.count + amount},
        where=UsageBucket.count <= limit - amount,
    ).returning(UsageBucket.count)
    if db.execute(stmt).scalar_one_or_none() is None:
        raise HTTPException(429, message)


def auth_budget(db: Session, request: Request, action: str, email: str = ""):
    hour, day, month = period_keys()
    # The server observes the peer address; arbitrary forwarded headers are not trusted.
    ip = scope_key(request.client.host if request.client else "unknown")
    message = "Too many requests. Please wait before trying again."
    if action == "login":
        consume(db, "login:global", hour, 1000, message)
        consume(db, f"login:ip:{ip}", hour, 50, message)
        consume(db, f"login:email:{scope_key(email)}", hour, 15, message)
    else:
        cap = 60 if action == "demo" else 30
        consume(db, f"{action}:global", day, cap, message)
        consume(db, f"{action}:global", month, cap * 10, message)
        consume(db, f"{action}:ip:{ip}", hour, 10, message)
    # Count attempted authentications, including duplicates and invalid passwords.
    db.commit()


def generation_limit(workspace: Workspace) -> int:
    config = settings()
    return config.ai_demo_daily_limit if workspace.demo_expires_at is not None else config.ai_workspace_daily_limit


def generation_usage(db: Session, workspace: Workspace) -> dict:
    _, day, _ = period_keys()
    limit = generation_limit(workspace)
    used = (
        db.scalar(
            select(UsageBucket.count).where(
                UsageBucket.scope == f"ai:workspace:{workspace.id}", UsageBucket.period == day
            )
        )
        or 0
    )
    return {"daily_limit": limit, "remaining": max(0, limit - used)}


def reserve_generation(db: Session, workspace: Workspace) -> str:
    _, day, month = period_keys()
    config = settings()
    consume(
        db,
        "ai:global:month",
        month,
        config.ai_global_monthly_limit,
        "The application's monthly AI generation limit has been reached.",
    )
    consume(
        db,
        "ai:global:day",
        day,
        config.ai_global_daily_limit,
        "The application's daily AI generation limit has been reached. Try again tomorrow (UTC).",
    )
    consume(
        db,
        f"ai:workspace:{workspace.id}",
        day,
        generation_limit(workspace),
        "Your workspace has reached its daily AI generation limit. Try again tomorrow (UTC).",
    )

    # Failed calls still consume actual provider capacity; separate anti-abuse
    # ceilings do not reduce a visitor's successful-generation allowance.
    message = "Too many generation requests. Please try again later."
    consume(db, "ai:attempt:month", month, max(config.ai_global_monthly_limit * 3, 1), message)
    consume(db, "ai:attempt:day", day, max(config.ai_global_daily_limit * 3, 1), message)
    consume(db, f"ai:attempt:workspace:{workspace.id}", day, max(generation_limit(workspace) * 3, 6), message)
    return day


def release_generation(db: Session, run: WorkflowRun, workspace_id: int):
    """Release the original reservation exactly once, even across UTC midnight."""
    if run.quota_day is None:
        return
    day = run.quota_day
    for scope, period in (
        ("ai:global:month", day[:7]),
        ("ai:global:day", day),
        (f"ai:workspace:{workspace_id}", day),
    ):
        db.execute(
            update(UsageBucket)
            .where(UsageBucket.scope == scope, UsageBucket.period == period, UsageBucket.count > 0)
            .values(count=UsageBucket.count - 1)
        )
    run.quota_day = None


def recover_stale_generations(db: Session, workspace_id: int | None = None):
    """Reclaim abandoned reservations after a deployment or worker interruption."""
    cutoff = now() - timedelta(seconds=180)  # beyond the 90s workflow budget
    query = (
        select(WorkflowRun, Deal.workspace_id)
        .join(Deal)
        .where(WorkflowRun.status.in_(["Queued", "Running"]), WorkflowRun.started_at < cutoff)
        .order_by(WorkflowRun.id)
        .with_for_update(of=WorkflowRun, skip_locked=True)
    )
    if workspace_id is not None:
        query = query.where(Deal.workspace_id == workspace_id)
    rows = db.execute(query).all()
    for run, owner_id in rows:
        release_generation(db, run, owner_id)
        run.status = "Failed"
        run.error = "Generation was interrupted. No generation allowance was used. Try again."
        # Actual completion time is unavailable after a process interruption.
        run.duration_ms = None
    if rows:
        db.commit()
