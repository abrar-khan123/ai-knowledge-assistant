"""Auth router: register, login, refresh rotation, logout invalidation."""
from __future__ import annotations

import logging
from datetime import UTC

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import RefreshToken, User
from ..schemas import LoginIn, RefreshIn, RegisterIn, TokenPair, UserOut
from ..security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    refresh_expiry,
    verify_password,
)

logger = logging.getLogger("app")
router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_pair(db: Session, user: User) -> TokenPair:
    access, expires_in = create_access_token(user.id)
    refresh = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(refresh),
            expires_at=refresh_expiry(),
        )
    )
    db.commit()
    return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in)


@router.post("/register", response_model=TokenPair)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    if settings.demo_mode:
        raise HTTPException(status_code=403, detail="Registration is disabled in the public demo.")
    # Rate limiting for auth endpoints lives in RateLimitMiddleware.

    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(
        email=email,
        display_name=payload.display_name or email.split("@")[0],
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    logger.info("registered user %s", email)
    return _issue_pair(db, user)


@router.post("/login", response_model=TokenPair)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    # Rate limiting for auth endpoints lives in RateLimitMiddleware.

    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    # Constant-ish response to avoid leaking which emails exist.
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return _issue_pair(db, user)


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshIn, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    from datetime import datetime

    token_hash = hash_refresh_token(payload.refresh_token)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if not row or row.revoked:
        raise HTTPException(status_code=401, detail="Invalid refresh token.")
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires < datetime.now(UTC):
        raise HTTPException(status_code=401, detail="Refresh token expired.")
    # Rotation: revoke the used token, issue a fresh pair.
    row.revoked = True
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User no longer exists.")
    return _issue_pair(db, user)


@router.post("/logout")
def logout(payload: RefreshIn, db: Session = Depends(get_db)) -> dict:
    token_hash = hash_refresh_token(payload.refresh_token)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row:
        row.revoked = True
        db.commit()
    return {"detail": "Logged out"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
