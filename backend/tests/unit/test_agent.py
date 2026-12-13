"""The Claude loop, driven by a scripted client: no network, no credentials."""

from types import SimpleNamespace as NS
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.core.config import Settings
from app.services import agent
from app.services.assistant_tools import TOOLS, Toolbox


class Script:
    """Stands in for anthropic.Anthropic and records each request."""

    def __init__(self, *responses: Any) -> None:
        self.responses, self.requests = list(responses), []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **request: Any) -> Any:
        self.requests.append({**request, "messages": list(request["messages"])})
        return self.responses.pop(0)


def say(text: str) -> Any:
    return NS(stop_reason="end_turn", content=[NS(type="text", text=text)])


def use(name: str, **args: Any) -> Any:
    block = NS(type="tool_use", id="t1", name=name, input=args)
    return NS(stop_reason="tool_use", content=[block])


@pytest.fixture
def toolbox(monkeypatch: pytest.MonkeyPatch) -> Toolbox:
    box = Toolbox(NS(tz=ZoneInfo("UTC"), today=None))  # type: ignore[arg-type]
    monkeypatch.setattr(
        box, "run", lambda name, raw: {"remaining": {"kcal": 1240, "protein_g": 88.4}}
    )
    monkeypatch.setattr(agent, "status_reply", lambda _: "1,240 kcal left today.")
    return box


def run(client: Script, box: Toolbox, text: str = "what's left?") -> Any:
    return agent.with_claude(client, box, text, [])  # type: ignore[arg-type]


def test_tool_result_is_returned_to_claude_and_quoted(toolbox: Toolbox) -> None:
    client = Script(use("get_day_status"), say("You have 1,240 kcal and 88 g of protein left."))
    out = run(client, toolbox)
    assert out.reply == "You have 1,240 kcal and 88 g of protein left."
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["tool_use_id"] == "t1" and not sent["is_error"]


def test_invented_number_gets_one_rewrite(toolbox: Toolbox) -> None:
    client = Script(
        use("get_day_status"), say("About 415 kcal per meal."), say("You have 1,240 kcal left.")
    )
    assert run(client, toolbox).reply == "You have 1,240 kcal left."
    assert "415" in client.requests[2]["messages"][-1]["content"]


def test_repeated_invention_is_replaced(toolbox: Toolbox) -> None:
    client = Script(
        use("get_day_status"), say("About 415 kcal per meal."), say("Roughly 410 kcal each.")
    )
    assert run(client, toolbox).reply == "1,240 kcal left today."


def test_bad_tool_input_is_reported_back(toolbox: Toolbox, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(name: str, raw: object) -> Any:
        raise ValueError("bad input")

    monkeypatch.setattr(toolbox, "run", fail)
    client = Script(use("draft_food_log", nonsense=1), say("Could you tell me again?"))
    assert run(client, toolbox).reply == "Could you tell me again?"
    assert client.requests[1]["messages"][-1]["content"][0]["is_error"]


def test_refusal_is_not_shown_as_an_answer(toolbox: Toolbox) -> None:
    with pytest.raises(agent.ClaudeUnavailable):
        run(Script(NS(stop_reason="refusal", content=[])), toolbox)


def test_number_guard() -> None:
    ok = agent.unsupported_numbers
    assert ok("You have 1,240 kcal and 88 g left", ['{"kcal": 1240, "p": 88.4}']) == []
    assert ok("That is 620 each", ['{"kcal": 1240}']) == [620]
    assert ok("There are 3 options", []) == []


def test_claude_is_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    def mode(**kw: Any) -> bool:
        monkeypatch.setattr(agent, "get_settings", lambda: Settings(_env_file=None, **kw))
        return agent.claude_enabled()

    assert not mode(assistant_mode="auto", anthropic_api_key=None)
    assert mode(assistant_mode="auto", anthropic_api_key="k")
    assert mode(assistant_mode="claude", anthropic_api_key=None)
    assert not mode(assistant_mode="rules", anthropic_api_key="k")


def test_tool_schemas_are_strict() -> None:
    def check(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for v in node.values():
                check(v)
        elif isinstance(node, list):
            for v in node:
                check(v)

    for tool in TOOLS:
        definition = tool.definition()
        assert definition["strict"]
        check(definition["input_schema"])
