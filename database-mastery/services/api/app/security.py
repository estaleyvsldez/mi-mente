"""Password hashing (Argon2id), access JWTs and rotating refresh tokens with reuse detection."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings
from .db import tx

_ph = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return _ph.verify(hashed, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def access_token(user_id: uuid.UUID) -> str:
    now = _now()
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=settings.access_minutes), "typ": "access"},
                      settings.jwt_secret, algorithm="HS256")


def _hash_refresh(tok: str) -> bytes:
    return hashlib.sha256(tok.encode()).digest()


def issue_tokens(user_id: uuid.UUID, family_id: uuid.UUID | None = None) -> dict:
    raw = secrets.token_urlsafe(48)
    with tx() as c:
        c.execute("INSERT INTO refresh_tokens(id,user_id,family_id,token_hash,expires_at) VALUES (%s,%s,%s,%s,%s)",
                  (uuid.uuid4(), user_id, family_id or uuid.uuid4(), _hash_refresh(raw), _now() + timedelta(days=settings.refresh_days)))
    return {"access_token": access_token(user_id), "refresh_token": raw, "token_type": "bearer", "expires_in": settings.access_minutes * 60}


def rotate_refresh(raw: str) -> dict:
    with tx() as c:
        row = c.execute("SELECT * FROM refresh_tokens WHERE token_hash=%s FOR UPDATE", (_hash_refresh(raw),)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_refresh")
        if row["revoked_at"] is not None:
            # Reuse of a rotated token: assume theft, revoke the whole family.
            c.execute("UPDATE refresh_tokens SET revoked_at=now() WHERE family_id=%s AND revoked_at IS NULL", (row["family_id"],))
            c.commit()
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh_reused")
        if row["expires_at"] < _now():
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "refresh_expired")
        c.execute("UPDATE refresh_tokens SET revoked_at=now() WHERE id=%s", (row["id"],))
    return issue_tokens(row["user_id"], row["family_id"])


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing_token")
    try:
        data = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    if data.get("typ") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    with tx() as c:
        user = c.execute("SELECT id, email, display_name, is_guest, onboarded FROM users WHERE id=%s", (data["sub"],)).fetchone()
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown_user")
    return user
