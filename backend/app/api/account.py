from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import auth
from app.core.auth import DB, CurrentUser
from app.models.schemas import Credentials, Me, ProfileIn
from app.models.tables import User
from app.services import ledger

router = APIRouter(tags=["account"])


@router.post("/auth/register", status_code=201)
def register(data: Credentials, db: DB, response: Response) -> Me:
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
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not auth.verify_password(data.password, user.password_hash if user else auth.DUMMY_HASH):
        raise HTTPException(401, "Email or password is incorrect")
    assert user is not None  # the dummy hash never verifies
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
