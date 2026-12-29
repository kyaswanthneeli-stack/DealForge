import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import demo_expired, hash_password, token_for, verify_password
from .config import settings
from .database import db_session
from .models import User, Workspace, now
from .schemas import AuthResponse, Login, Register
from .seed import populate_demo
from .usage import auth_budget, generation_usage

router = APIRouter(prefix="/auth", tags=["authentication"])
_dummy_hash = hash_password(secrets.token_urlsafe(32))


def user_info(db: Session, user: User) -> dict:
    workspace = db.get(Workspace, user.workspace_id)
    return {
        "name": user.name,
        "email": user.email,
        "workspace": {"id": workspace.id, "name": workspace.name, "currency": workspace.currency},
        "model_configured": bool(settings().llm_api_key),
        "model": settings().llm_model,
        "demo": settings().demo_seed or workspace.demo_expires_at is not None,
        "demo_expires_at": workspace.demo_expires_at.isoformat() if workspace.demo_expires_at else None,
        "generation": generation_usage(db, workspace),
    }


def session_response(db: Session, user: User, workspace: Workspace) -> dict:
    return {"token": token_for(user, workspace), "user": user_info(db, user)}


@router.post("/login", response_model=AuthResponse)
def login(payload: Login, request: Request, db: Session = Depends(db_session)):
    email = payload.email.strip().lower()
    auth_budget(db, request, "login", email)
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(payload.password, user.password_hash if user else _dummy_hash)
    if user is None or not valid:
        raise HTTPException(401, "Email or password is incorrect.")
    workspace = db.get(Workspace, user.workspace_id)
    if demo_expired(workspace):
        raise HTTPException(401, "This demo session has expired. Start a new demo.")
    return session_response(db, user, workspace)


@router.post("/register", status_code=201, response_model=AuthResponse)
def register(payload: Register, request: Request, db: Session = Depends(db_session)):
    if not settings().public_registration:
        raise HTTPException(403, "Account registration is currently closed.")
    auth_budget(db, request, "register")
    if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
        raise HTTPException(409, "This email already has an account. Sign in instead.")
    workspace = Workspace(name=payload.workspace)
    db.add(workspace)
    db.flush()
    user = User(
        workspace_id=workspace.id, name=payload.name, email=payload.email, password_hash=hash_password(payload.password)
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This email already has an account. Sign in instead.") from None
    return session_response(db, user, workspace)


@router.post("/demo", status_code=201, response_model=AuthResponse)
def demo(request: Request, db: Session = Depends(db_session)):
    if not settings().public_demo:
        raise HTTPException(403, "The public demo is currently unavailable.")
    auth_budget(db, request, "demo")
    workspace = Workspace(
        name="Northline Studio · Demo",
        demo_expires_at=now() + timedelta(minutes=settings().demo_session_minutes),
    )
    db.add(workspace)
    db.flush()
    user = User(
        workspace_id=workspace.id,
        name="Demo visitor",
        email=f"demo-{secrets.token_hex(16)}@demo.dealforge.invalid",
        password_hash=hash_password(secrets.token_urlsafe(32)),
    )
    db.add(user)
    populate_demo(db, workspace)
    db.commit()
    return session_response(db, user, workspace)
