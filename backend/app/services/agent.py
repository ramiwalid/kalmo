"""Assistant orchestration: Claude with tools, or rules when Claude isn't configured.

"Zero LLM math" is enforced, not just requested. Every number in Claude's reply must appear in a
tool result or in the conversation. One that doesn't gets a single rewrite, then the reply is
replaced with a template built from the same tool results.
"""

import json
import logging
import re
from collections.abc import Iterable, Sequence
from datetime import datetime
from functools import lru_cache
from typing import Any

import anthropic
from pydantic import ValidationError

from app.core.config import get_settings
from app.models.schemas import AssistantOut, ChatTurn, DraftItem
from app.services import nl_parser
from app.services.assistant_tools import TOOLS, Json, NoArgs, Toolbox
from app.services.ledger import Ledger

log = logging.getLogger(__name__)

MAX_STEPS = 6
BETAS = ["server-side-fallback-2026-07-01"]

SYSTEM = """\
You are the assistant inside a nutrition tracking app for people managing body composition. You \
turn what people say they ate into log drafts, and you answer questions about their numbers.

Numbers come from tools. Never calculate, estimate, add up, convert or recall a calorie, macro, \
weight or date yourself, including simple sums and differences. Quote tool results as given. If \
no tool provides a number, say what you can't tell them instead.

When the user mentions food they ate or want to log, call draft_food_log. The app shows the \
draft as a card with every item, its macros, any question that needs answering as tappable \
choices, and a button to log it. So don't list the items or repeat the questions: confirm in one \
short sentence, for example "Here's lunch. One quick question on the rice." Nothing is logged \
until the user taps the button, so never say that it has been logged. If an item has \
confident_match false, say that one is only the closest match. If the user corrects an \
earlier draft, send the full corrected list.

Going over target is an ordinary scheduling problem. Don't praise, scold, or use words like \
cheat, bad, guilty or ruined. State where things stand and offer an option.

Reply in plain text without markdown, in at most three short sentences. For questions about \
medical conditions or disordered eating, suggest talking to a doctor or dietitian and leave \
targets out of it."""

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


class ClaudeUnavailable(Exception):
    pass


@lru_cache
def _client() -> anthropic.Anthropic:
    # api_key=None (ASSISTANT_MODE=claude) lets the SDK use an `ant auth login` sign-in.
    return anthropic.Anthropic(
        api_key=get_settings().anthropic_api_key, timeout=30.0, max_retries=1
    )


def claude_enabled() -> bool:
    """Opt-in: a key in our own settings, or an explicit mode. Never an ambient sign-in."""
    settings = get_settings()
    if settings.assistant_mode == "auto":
        return bool(settings.anthropic_api_key)
    return settings.assistant_mode == "claude"


def _numbers(text: str) -> list[float]:
    return [float(n.replace(",", "")) for n in _NUMBER.findall(text)]


def unsupported_numbers(reply: str, sources: Iterable[str]) -> list[float]:
    """Numbers in the reply that no source contains, allowing for rounding.

    Integers up to 10 are let through: they are counts ("3 options"), not measurements.
    """
    known = [n for s in sources for n in _numbers(s)]
    return [
        n
        for n in _numbers(reply)
        if not (n <= 10 and n == int(n)) and not any(abs(n - k) <= 0.5 for k in known)
    ]


def _ask(client: anthropic.Anthropic, messages: list[Json]) -> Any:
    settings = get_settings()
    request: Json = {
        "model": settings.anthropic_model,
        "max_tokens": 4000,
        "system": SYSTEM,
        "tools": [t.definition() for t in TOOLS],
        "messages": messages,
        "output_config": {"effort": settings.anthropic_effort},
        "cache_control": {"type": "ephemeral"},
        "betas": BETAS,
        "fallbacks": "default",
    }
    try:
        response = client.beta.messages.create(**request)
    except anthropic.AuthenticationError as e:
        raise ClaudeUnavailable("credentials were rejected") from e
    except anthropic.RateLimitError as e:
        raise ClaudeUnavailable("rate limited") from e
    except anthropic.APIStatusError as e:
        raise ClaudeUnavailable(f"API error {e.status_code}") from e
    except anthropic.APIConnectionError as e:
        raise ClaudeUnavailable("could not reach the API") from e
    if response.stop_reason in ("refusal", "max_tokens"):
        raise ClaudeUnavailable(f"stopped early: {response.stop_reason}")
    return response


def _run_tools(toolbox: Toolbox, response: Any, seen: list[str]) -> list[Json]:
    results: list[Json] = []
    for block in response.content:
        if block.type != "tool_use":
            continue
        try:
            content, failed = json.dumps(toolbox.run(block.name, block.input)), False
            seen.append(content)
        except (ValidationError, ValueError) as e:
            content, failed = str(e), True
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": content,
                "is_error": failed,
            }
        )
    return results


def with_claude(
    client: anthropic.Anthropic, toolbox: Toolbox, text: str, history: Sequence[ChatTurn]
) -> AssistantOut:
    now = datetime.now(toolbox.ledger.tz)
    # The API needs a user turn first; a trimmed history may start with the assistant.
    turns = list(history)
    while turns and turns[0].role == "assistant":
        turns.pop(0)
    messages: list[Json] = [{"role": t.role, "content": t.text} for t in turns]
    messages.append({"role": "user", "content": f"[{now:%A, %H:%M}]\n{text}"})
    seen = [text, *(t.text for t in history)]
    rewritten = False

    for _ in range(MAX_STEPS):
        response = _ask(client, messages)
        messages.append({"role": "assistant", "content": response.content})
        results = _run_tools(toolbox, response, seen)
        if results:
            messages.append({"role": "user", "content": results})
            continue
        reply = " ".join(b.text for b in response.content if b.type == "text").strip()
        made_up = unsupported_numbers(reply, seen)
        if reply and not made_up:
            return AssistantOut(mode="claude", reply=reply, draft=toolbox.draft)
        if rewritten:
            log.warning("Replaced a reply with unsupported numbers: %s", made_up)
            break
        rewritten = True
        messages.append(
            {
                "role": "user",
                "content": "[app] These numbers are not in any tool result: "
                f"{made_up}. Rewrite the reply using only numbers the tools returned, or none.",
            }
        )
    reply = _draft_reply(toolbox.draft) if toolbox.draft else status_reply(toolbox)
    return AssistantOut(mode="claude", reply=reply, draft=toolbox.draft)


# --- rules -----------------------------------------------------------------------------------


def _draft_reply(draft: Sequence[DraftItem]) -> str:
    found = [d for d in draft if d.food]
    missing = [d.text for d in draft if not d.food]
    questions = sum(d.clarification is not None for d in found)
    parts = []
    if found:
        kcal = sum(d.macros.kcal for d in found)
        parts.append(f"{len(found)} item{'s' * (len(found) != 1)}, {kcal:,.0f} kcal.")
    if questions == 1:
        parts.append("One answer below could change that.")
    elif questions:
        parts.append(f"{questions} answers below could change that.")
    unsure = sum(not d.confident for d in found)
    if unsure:
        parts.append(
            f"{unsure} {'is' if unsure == 1 else 'are'} only a closest match, so check it."
        )
    if missing:
        parts.append(f"I couldn't find {', '.join(missing)}.")
    return " ".join(parts)


def status_reply(toolbox: Toolbox) -> str:
    day = toolbox.ledger.day(toolbox.ledger.today)
    left = day.remaining
    if left.kcal < 0:
        return (
            f"You're {-left.kcal:,.0f} kcal past today's target of {day.target.kcal:,.0f}. "
            "The Today tab has ways to balance it out."
        )
    carbs, label = (
        (left.carb_g - left.fiber_g, "net carbs") if day.net_carbs else (left.carb_g, "carbs")
    )
    return (
        f"{left.kcal:,.0f} kcal left today: {max(0, left.protein_g):.0f} g protein, "
        f"{max(0, carbs):.0f} g {label}, {max(0, left.fat_g):.0f} g fat."
    )


def _solver_reply(toolbox: Toolbox) -> str:
    s = toolbox.solve_remaining_macros(NoArgs())
    if "error" in s:
        return "Add a few staples on the Solver tab and I can work out exact portions."
    if not s["portions"]:
        return "Your macros for today are already covered."
    items = ", ".join(
        f"{p['grams']:.0f} g {' '.join(p['food'].lower().split(',')[:2])}" for p in s["portions"]
    )
    ending = "" if s["status"] == "exact" else " That's as close as these foods get."
    return f"From your pantry: {items}.{ending}"


def _recovery_reply(toolbox: Toolbox) -> str:
    r = toolbox.ledger.recovery(toolbox.ledger.today)
    if not r.options:
        return status_reply(toolbox)
    text = f"You're {r.surplus_kcal:,.0f} kcal over today."
    even = next((o for o in r.options if o.available and o.days), None)
    if even:
        trim = max(-d.delta_kcal for d in even.days)
        text += f" Trimming up to {trim:,.0f} kcal a day this week would absorb it."
    return text + " The Today tab has all the options."


def _trend_reply(toolbox: Toolbox) -> str:
    s = toolbox.ledger.trends(7).summary
    imperial = toolbox.ledger.profile.units == "imperial"
    factor, unit = (2.20462, "lb") if imperial else (1.0, "kg")
    text = f"Trend weight is {s.trend_kg * factor:.1f} {unit}" if s.trend_kg else "No weigh-ins yet"
    if s.weekly_change_kg is not None:
        text += f", {s.weekly_change_kg * factor:+.1f} {unit} over the last week"
    source = "from your data" if s.tdee_status == "adaptive" else "by formula, until you log more"
    return f"{text}. TDEE is about {s.tdee_kcal:,.0f} kcal, {source}."


def _insight_reply(toolbox: Toolbox) -> str:
    r = toolbox.ledger.insights()
    if r.insights:
        top = r.insights[0]
        return f"{top.title}. {top.detail} {top.action}"
    need = r.days_needed - r.logged_days
    if need > 0:
        return f"Log {need} more full days and I can look for patterns."
    return "No strong pattern in the last four weeks."


_INTENTS = [
    (r"\b(went over|over ?(ate|shot)|over (my )?(target|budget|calories))\b", _recovery_reply),
    (r"\bwhat (should|can|could) i (eat|have)\b|\b(fill|hit|finish) my macros\b", _solver_reply),
    (r"\b(patterns?|insights?|why do i)\b", _insight_reply),
    (r"\b(tdee|trend|maintenance|my weight|goal date)\b", _trend_reply),
    (r"\b(left|remaining|how am i doing|so far|status)\b", status_reply),
]


def with_rules(toolbox: Toolbox, text: str) -> AssistantOut:
    for pattern, answer in _INTENTS:
        if re.search(pattern, text, re.I):
            return AssistantOut(mode="rules", reply=answer(toolbox), draft=[])
    items = [] if text.rstrip().endswith("?") else nl_parser.parse(text)
    if not items:
        reply = (
            'Tell me what you ate, like "200 g chicken, a cup of rice", or ask what\'s left today.'
        )
        return AssistantOut(mode="rules", reply=reply, draft=[])
    draft = toolbox.draft_items(items)
    return AssistantOut(mode="rules", reply=_draft_reply(draft), draft=draft)


def respond(ledger: Ledger, text: str, history: Sequence[ChatTurn]) -> AssistantOut:
    if claude_enabled():
        try:
            return with_claude(_client(), Toolbox(ledger), text, history)
        except (ClaudeUnavailable, anthropic.AnthropicError, TypeError) as e:
            log.warning("Assistant fell back to rules: %s", e)
    return with_rules(Toolbox(ledger), text)


def over_daily_limit(ledger: Ledger, text: str) -> AssistantOut:
    """Logging must keep working when the Claude allowance is used up."""
    answer = with_rules(Toolbox(ledger), text)
    note = "Today's Claude messages are used up, so the built-in parser read this one. "
    return answer.model_copy(update={"reply": note + answer.reply})
