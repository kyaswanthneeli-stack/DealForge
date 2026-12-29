"""Persistent, atomic budget accounting shared by all application workers."""

import hashlib
import hmac

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .config import settings
from .models import UsageBucket, Workspace, now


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


def reserve_generation(db: Session, workspace: Workspace):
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
