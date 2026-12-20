"""Supplements taken daily: a list, and which were checked off on each day."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.auth import DB, CurrentUser
from app.models.schemas import SupplementIn, SupplementOut
from app.models.tables import Supplement, SupplementTaken, User

router = APIRouter(tags=["supplements"])
MAX_SUPPLEMENTS = 40


def _own(db: Session, user: User, supplement_id: int) -> Supplement:
    row = db.get(Supplement, supplement_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Supplement not found")
    return row


def _out(row: Supplement, taken: bool) -> SupplementOut:
    return SupplementOut(id=row.id, name=row.name, dose=row.dose, taken=taken)


@router.get("/supplements")
def list_supplements(
    user: CurrentUser, db: DB, date: Annotated[dt.date, Query()]
) -> list[SupplementOut]:
    """In the order they were added, each with whether it was taken on `date`."""
    taken = select(SupplementTaken.supplement_id).where(SupplementTaken.date == date)
    rows = db.execute(
        select(Supplement, Supplement.id.in_(taken).label("taken"))
        .where(Supplement.user_id == user.id)
        .order_by(Supplement.id)
    )
    return [_out(r.Supplement, r.taken) for r in rows]


@router.post("/supplements", status_code=201)
def add_supplement(data: SupplementIn, user: CurrentUser, db: DB) -> SupplementOut:
    count = db.scalar(select(func.count()).where(Supplement.user_id == user.id)) or 0
    if count >= MAX_SUPPLEMENTS:
        raise HTTPException(409, f"That's {MAX_SUPPLEMENTS} supplements. Remove one first.")
    row = Supplement(
        user_id=user.id, name=data.name.strip(), dose=(data.dose or "").strip() or None
    )
    db.add(row)
    db.commit()
    return _out(row, False)


@router.put("/supplements/{supplement_id}")
def edit_supplement(
    supplement_id: int, data: SupplementIn, user: CurrentUser, db: DB
) -> SupplementOut:
    row = _own(db, user, supplement_id)
    row.name = data.name.strip()
    row.dose = (data.dose or "").strip() or None
    db.commit()
    return _out(row, False)


@router.delete("/supplements/{supplement_id}", status_code=204)
def delete_supplement(supplement_id: int, user: CurrentUser, db: DB) -> None:
    db.delete(_own(db, user, supplement_id))
    db.commit()


# Checking off is idempotent, so the app can queue it offline and resend it safely.
@router.put("/supplements/{supplement_id}/taken/{date}", status_code=204)
def mark_taken(supplement_id: int, date: dt.date, user: CurrentUser, db: DB) -> None:
    _own(db, user, supplement_id)
    db.execute(
        insert(SupplementTaken)
        .values(supplement_id=supplement_id, date=date)
        .on_conflict_do_nothing()
    )
    db.commit()


@router.delete("/supplements/{supplement_id}/taken/{date}", status_code=204)
def unmark_taken(supplement_id: int, date: dt.date, user: CurrentUser, db: DB) -> None:
    _own(db, user, supplement_id)
    db.execute(
        delete(SupplementTaken).where(
            SupplementTaken.supplement_id == supplement_id, SupplementTaken.date == date
        )
    )
    db.commit()
