import hashlib
import hmac
import secrets
from threading import BoundedSemaphore
from datetime import timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import db_session
from .models import User, Workspace, now

bearer = HTTPBearer(auto_error=False)
# Bound memory-intensive password hashing on the small public demo instance.
_password_slots = BoundedSemaphore(3)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    with _password_slots:
        digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    return salt + ":" + digest


def verify_password(password: str, encoded: str) -> bool:
    salt, expected = encoded.split(":")
    with _password_slots:
        actual = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    return hmac.compare_digest(actual, expected)


def demo_expired(workspace: Workspace) -> bool:
    expiry = workspace.demo_expires_at
    if expiry is None:
        return False
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return expiry <= now()


def token_for(user: User, workspace: Workspace | None = None) -> str:
    expires = now() + timedelta(minutes=settings().token_minutes)
    if workspace is not None and workspace.demo_expires_at is not None:
        demo_expiry = workspace.demo_expires_at
        if demo_expiry.tzinfo is None:
            demo_expiry = demo_expiry.replace(tzinfo=timezone.utc)
        expires = min(expires, demo_expiry)
    return jwt.encode(
        {"sub": str(user.id), "exp": expires},
        settings().jwt_secret,
        algorithm="HS256",
    )


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(db_session)):
    try:
        if credentials is None:
            raise ValueError("Missing token")
        claims = jwt.decode(
            credentials.credentials, settings().jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]}
        )
        user = db.get(User, int(claims["sub"]))
        if user is None or demo_expired(db.get(Workspace, user.workspace_id)):
            raise ValueError("Unknown or expired user")
        return user
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Your session has expired. Sign in again.") from None
