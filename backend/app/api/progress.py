import datetime as dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.core.auth import DB, CurrentUser
from app.models.schemas import (
    CheckInDecision,
    CheckInOut,
    InsightsOut,
    RecoveryChoice,
    RecoveryOut,
    TrendsOut,
    WeighInIn,
)
from app.models.tables import WeighIn
from app.services.ledger import Ledger, save_weight

router = APIRouter(tags=["progress"])


@router.put("/weights", status_code=204)
def put_weight(data: WeighInIn, user: CurrentUser, db: DB) -> None:
    if data.date > Ledger.of(db, user).today:
        raise HTTPException(422, "That date is in the future")
    save_weight(db, user, data.date, data.weight_kg)
    db.commit()


@router.delete("/weights/{day}", status_code=204)
def delete_weight(day: dt.date, user: CurrentUser, db: DB) -> None:
    row = db.get(WeighIn, (user.id, day))
    if row is None:
        raise HTTPException(404, "No weigh-in on that day")
    count = db.scalar(select(func.count()).where(WeighIn.user_id == user.id))
    if count == 1:
        raise HTTPException(409, "This is your only weigh-in. Log another before removing it.")
    db.delete(row)
    db.commit()


@router.get("/trends")
def get_trends(
    user: CurrentUser, db: DB, days: Annotated[int, Query(ge=7, le=365)] = 90
) -> TrendsOut:
    return Ledger.of(db, user).trends(days)


@router.get("/checkin")
def get_check_in(user: CurrentUser, db: DB) -> CheckInOut:
    return Ledger.of(db, user).check_in()


@router.post("/checkin")
def decide_check_in(data: CheckInDecision, user: CurrentUser, db: DB) -> CheckInOut:
    return Ledger.of(db, user).decide_check_in(data.accept)


@router.get("/recovery/{day}")
def get_recovery(day: dt.date, user: CurrentUser, db: DB) -> RecoveryOut:
    return Ledger.of(db, user).recovery(day)


@router.post("/recovery")
def apply_recovery(data: RecoveryChoice, user: CurrentUser, db: DB) -> RecoveryOut:
    ledger = Ledger.of(db, user)
    ledger.apply_recovery(data.date, data.strategy)
    return ledger.recovery(data.date)


@router.delete("/recovery/{day}", status_code=204)
def cancel_recovery(day: dt.date, user: CurrentUser, db: DB) -> None:
    Ledger.of(db, user).cancel_recovery(day)


@router.get("/insights")
def get_insights(user: CurrentUser, db: DB) -> InsightsOut:
    return Ledger.of(db, user).insights()
