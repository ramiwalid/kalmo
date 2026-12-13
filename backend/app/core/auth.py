"""Password hashing and opaque, revocable session cookies (stdlib only)."""

import hashlib
import hmac
import secrets
import threading
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models.tables import AuthSession, PasswordReset, User

COOKIE = "session"
_N, _R, _P = 2**15, 8, 1
_MAXMEM = 64 * 1024 * 1024
# Each hash takes 32 MB, so a flood of sign-ins could exhaust a small server.
_hashing = threading.BoundedSemaphore(2)


def _scrypt(password: str, salt: bytes) -> bytes:
    with _hashing:
        return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


# Verified against when the email is unknown, so both paths cost the same time.
DUMMY_HASH = hash_password(secrets.token_hex(8))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, response: Response) -> None:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=settings.session_days)
    db.add(
        AuthSession(
            token_hash=_token_hash(token), user_id=user.id, expires_at=datetime.now(UTC) + lifetime
        )
    )
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path="/",
    )


def end_session(db: Session, token: str | None, response: Response) -> None:
    if token:
        row = db.get(AuthSession, _token_hash(token))
        if row:
            db.delete(row)
            db.commit()
    response.delete_cookie(
        COOKIE, path="/", httponly=True, samesite="lax", secure=get_settings().secure_cookies
    )


RESET_MINUTES = 60


def create_reset_token(db: Session, user: User) -> str:
    """A new link replaces any earlier one."""
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(minutes=RESET_MINUTES)
    db.add(PasswordReset(token_hash=_token_hash(token), user_id=user.id, expires_at=expires))
    db.commit()
    return token


def reset_password(db: Session, token: str, password: str) -> User | None:
    """Use up the token, change the password and sign out every device."""
    row = db.execute(
        delete(PasswordReset)
        .where(PasswordReset.token_hash == _token_hash(token))
        .returning(PasswordReset.user_id, PasswordReset.expires_at)
    ).one_or_none()
    user = db.get(User, row.user_id) if row and row.expires_at > datetime.now(UTC) else None
    if user:
        user.password_hash = hash_password(password)
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()
    return user


def current_user(
    db: Annotated[Session, Depends(get_db)], session: Annotated[str | None, Cookie()] = None
) -> User:
    row = db.get(AuthSession, _token_hash(session)) if session else None
    if row is None or row.expires_at <= datetime.now(UTC):
        raise HTTPException(401, "Not signed in")
    return row.user


DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(current_user)]
