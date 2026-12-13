import hmac
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import auth
from app.core.auth import DB, CurrentUser
from app.core.config import get_settings
from app.core.ratelimit import login_attempts, signup_attempts
from app.models.schemas import Credentials, Me, ProfileIn, Registration, SignupOut
from app.models.tables import User
from app.services import ledger

router = APIRouter(tags=["account"])


@router.get("/auth/signup")
def signup() -> SignupOut:
    settings = get_settings()
    code = settings.signup_code is not None
    return SignupOut(open=code or not settings.production, code_required=code)


@router.post("/auth/register", status_code=201)
def register(data: Registration, db: DB, response: Response) -> Me:
    rules = signup()
    if not rules.open:
        raise HTTPException(403, "This app isn't accepting new accounts")
    expected = get_settings().signup_code
    if expected and not hmac.compare_digest((data.signup_code or "").encode(), expected.encode()):
        # Only wrong codes count, so a guesser runs out of tries without using up real sign-ups.
        signup_attempts.require(db, "wrong code", 20, "Too many wrong codes. Try again in an hour.")
        raise HTTPException(403, "That invite code isn't right")
    user = User(email=data.email.lower(), password_hash=auth.hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as e:
        raise HTTPException(409, "That email already has an account. Sign in instead.") from e
    auth.start_session(db, user, response)
    return Me.model_validate(user)


@router.post("/auth/login")
def login(data: Credentials, db: DB, response: Response) -> Me:
    email = data.email.lower()
    login_attempts.require(db, email, 10, "Too many sign-in attempts. Try again in 15 minutes.")
    user = db.scalar(select(User).where(User.email == email))
    if not auth.verify_password(data.password, user.password_hash if user else auth.DUMMY_HASH):
        raise HTTPException(401, "Email or password is incorrect")
    assert user is not None  # the dummy hash never verifies
    login_attempts.clear(db, email)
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
