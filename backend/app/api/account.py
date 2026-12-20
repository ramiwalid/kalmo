import hmac
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import auth
from app.core.auth import DB, CurrentUser
from app.core.config import get_settings
from app.core.ratelimit import Limiter, login_attempts, reset_requests, signup_attempts
from app.models.schemas import (
    Credentials,
    ForgotPassword,
    Me,
    PreferencesIn,
    ProfileIn,
    Registration,
    ResetPassword,
    TargetsIn,
)
from app.models.tables import User
from app.services import ledger, mail

router = APIRouter(tags=["account"])


def _limit_by_address(db: Session, request: Request, limiter: Limiter) -> None:
    """Slow down one machine making many accounts or sending many emails."""
    if not get_settings().production:
        return
    # Vercel sets this header itself, so a visitor can't make it up.
    address = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    limiter.require(db, f"address {address}", 10, "Too many tries from here. Wait an hour.")


@router.post("/auth/register", status_code=201)
def register(data: Registration, db: DB, request: Request, response: Response) -> Me:
    _limit_by_address(db, request, signup_attempts)
    settings = get_settings()
    if settings.signup_code:
        given, expected = data.signup_code.strip().encode(), settings.signup_code.encode()
        if not hmac.compare_digest(given, expected):
            # Only wrong codes count, so guessing runs out of tries without blocking real sign-ups.
            signup_attempts.require(
                db, "wrong code", 20, "Too many wrong codes. Try again in an hour."
            )
            raise HTTPException(403, "That sign-up code isn't right")
    elif settings.production:
        raise HTTPException(503, "Sign-up isn't ready yet: this site has no sign-up code set.")
    user = User(email=data.email.lower(), password_hash=auth.hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as e:
        raise HTTPException(409, "That email already has an account. Log in instead.") from e
    auth.start_session(db, user, response)
    return Me.model_validate(user)


@router.post("/auth/login")
def login(data: Credentials, db: DB, response: Response) -> Me:
    email = data.email.lower()
    login_attempts.require(db, email, 10, "Too many tries. Wait 15 minutes or reset your password.")
    user = db.scalar(select(User).where(User.email == email))
    if not auth.verify_password(data.password, user.password_hash if user else auth.DUMMY_HASH):
        raise HTTPException(401, "Email or password is incorrect")
    assert user is not None  # the dummy hash never verifies
    login_attempts.clear(db, email)
    auth.start_session(db, user, response)
    return Me.model_validate(user)


@router.post("/auth/forgot", status_code=204)
def forgot_password(data: ForgotPassword, db: DB, request: Request) -> None:
    """Email a reset link. The answer is the same whether or not the account exists."""
    if not mail.ready():
        raise HTTPException(503, "Password reset emails aren't set up on this site yet.")
    email = data.email.lower()
    _limit_by_address(db, request, reset_requests)
    reset_requests.require(db, email, 4, "We've sent several links already. Try again in an hour.")
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        return
    try:
        mail.send_password_reset(user.email, auth.create_reset_token(db, user))
    except mail.NotSent as e:
        raise HTTPException(502, "The email couldn't be sent. Try again in a few minutes.") from e


@router.post("/auth/reset")
def reset_password(data: ResetPassword, db: DB, response: Response) -> Me:
    user = auth.reset_password(db, data.token, data.password)
    if user is None:
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    login_attempts.clear(db, user.email)
    auth.start_session(db, user, response)
    return Me.model_validate(user)


@router.post("/auth/logout", status_code=204)
def logout(db: DB, response: Response, session: Annotated[str | None, Cookie()] = None) -> None:
    auth.end_session(db, session, response)


@router.get("/me")
def me(user: CurrentUser) -> Me:
    return Me.model_validate(user)


@router.put("/me/profile")
def put_profile(data: ProfileIn, user: CurrentUser, db: DB) -> Me:
    ledger.save_profile(db, user, data)
    return Me.model_validate(user)


@router.put("/me/targets")
def put_targets(data: TargetsIn, user: CurrentUser, db: DB) -> Me:
    """Custom targets hold every day until changed; auto goes back to the profile's."""
    book = ledger.Ledger.of(db, user)
    if data.mode == "custom":
        assert data.protein_g is not None and data.carb_g is not None and data.fat_g is not None
        book.set_custom_target(data.protein_g, data.carb_g, data.fat_g)
    else:
        book.use_calculated_targets()
    db.commit()
    return Me.model_validate(user)


@router.patch("/me/preferences")
def patch_preferences(data: PreferencesIn, user: CurrentUser, db: DB) -> Me:
    book = ledger.Ledger.of(db, user)
    book.profile.net_carbs = data.net_carbs
    db.commit()
    return Me.model_validate(user)
