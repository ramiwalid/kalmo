from fastapi import APIRouter

from app.core.auth import DB, CurrentUser
from app.models.schemas import AssistantIn, AssistantOut
from app.services import agent
from app.services.ledger import Ledger

router = APIRouter(tags=["assistant"])


@router.post("/assistant")
def message(data: AssistantIn, user: CurrentUser, db: DB) -> AssistantOut:
    return agent.respond(Ledger.of(db, user), data.text, data.history)
