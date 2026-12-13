from fastapi import APIRouter

from app.core.auth import DB, CurrentUser
from app.core.config import get_settings
from app.core.ratelimit import assistant_burst, assistant_daily
from app.models.schemas import AssistantIn, AssistantOut
from app.services import agent
from app.services.ledger import Ledger

router = APIRouter(tags=["assistant"])


@router.post("/assistant")
def message(data: AssistantIn, user: CurrentUser, db: DB) -> AssistantOut:
    settings, key = get_settings(), str(user.id)
    ledger = Ledger.of(db, user)
    assistant_burst.require(
        db, key, settings.assistant_per_minute, "That's a lot of messages at once. Wait a minute."
    )
    if agent.claude_enabled() and not (
        assistant_daily.add(db, key, settings.assistant_per_day)
        and assistant_daily.add(db, "everyone", settings.assistant_per_day_total)
    ):
        return agent.over_daily_limit(ledger, data.text)
    return agent.respond(ledger, data.text, data.history)
