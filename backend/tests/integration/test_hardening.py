"""What stands between the public internet and the data, and the Claude bill."""

import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.db import get_db
from app.models.schemas import AssistantOut
from app.services import agent

PUBLIC = {
    ("GET", "/health"),
    ("GET", "/api/health"),
    ("GET", "/api/auth/signup"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
}


def test_every_other_route_needs_a_session(client: TestClient) -> None:
    from app.api import account, assistant, foods, log, progress, solver

    client.cookies.clear()
    checked = 0
    for module in (account, assistant, foods, log, progress, solver):
        for route in module.router.routes:
            assert isinstance(route, APIRoute)
            for method in route.methods:
                path = "/api" + route.path
                if (method, path) in PUBLIC:
                    continue
                r = client.request(method, re.sub(r"\{[^}]+\}", "1", path))
                assert r.status_code == 401, f"{method} {path} answered {r.status_code}"
                checked += 1
    assert checked >= 20


def test_health_reports_a_lost_database(client: TestClient) -> None:
    from sqlalchemy.exc import OperationalError

    from app.main import app

    assert client.get("/health").json() == {"status": "ok"}

    class Down:
        def execute(self, _: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("gone"))

    app.dependency_overrides[get_db] = Down
    try:
        assert client.get("/health").status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_answers_are_never_cached_by_the_cdn(client: TestClient) -> None:
    assert client.get("/api/me").headers["cache-control"] == "private, no-store"


def test_only_listed_origins_may_read_answers(client: TestClient) -> None:
    ok = client.get("/api/me", headers={"Origin": "https://app.example"})
    assert ok.headers["access-control-allow-origin"] == "https://app.example"
    other = client.get("/api/me", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


class TestSignUp:
    def register(self, c: TestClient, email: str, code: str | None = None) -> int:
        body = {"email": email, "password": "correct horse", "signup_code": code}
        return c.post("/api/auth/register", json=body).status_code

    def test_closed_in_production_without_a_code(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "environment", "production")
        assert client.get("/api/auth/signup").json() == {"open": False, "code_required": False}
        assert self.register(client, "closed@example.com") == 403

    def test_needs_the_code_when_one_is_set(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "signup_code", "let-me-in")
        assert client.get("/api/auth/signup").json() == {"open": True, "code_required": True}
        assert self.register(client, "code@example.com") == 403
        assert self.register(client, "code@example.com", "guess") == 403
        assert self.register(client, "code@example.com", "let-me-in") == 201

    def test_guessing_the_code_runs_out_of_tries(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "signup_code", "let-me-in")
        answers = [self.register(client, "guess@example.com", str(i)) for i in range(21)]
        assert answers == [403] * 20 + [429]

    def test_the_session_cookie_is_secure_in_production(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "environment", "production")
        email = client.get("/api/me").json()["email"]
        r = client.post("/api/auth/login", json={"email": email, "password": "correct horse"})
        cookie = r.headers["set-cookie"].lower()
        assert all(part in cookie for part in ("secure", "httponly", "samesite=lax"))


def test_password_guessing_is_limited(client: TestClient) -> None:
    email = client.get("/api/me").json()["email"]

    def login(password: str) -> int:
        body = {"email": email, "password": password}
        return client.post("/api/auth/login", json=body).status_code

    assert [login("wrong horse") for _ in range(9)] == [401] * 9
    assert login("correct horse") == 200  # a success starts the count again
    assert [login("wrong horse") for _ in range(10)] == [401] * 10
    assert login("correct horse") == 429


class TestAssistantLimits:
    def say(self, c: TestClient, text: str = "a banana") -> tuple[int, dict[str, object]]:
        r = c.post("/api/assistant", json={"text": text, "history": []})
        return r.status_code, r.json()

    def test_a_loop_is_stopped(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(get_settings(), "assistant_per_minute", 3)
        assert [self.say(client)[0] for _ in range(4)] == [200, 200, 200, 429]

    def test_logging_carries_on_without_claude_past_the_daily_limit(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []

        def claude(*args: object) -> AssistantOut:
            calls.append("paid")
            return AssistantOut(mode="claude", reply="ok", draft=[])

        monkeypatch.setattr(agent, "claude_enabled", lambda: True)
        monkeypatch.setattr(agent, "_client", lambda: None)
        monkeypatch.setattr(agent, "with_claude", claude)
        monkeypatch.setattr(get_settings(), "assistant_per_day", 2)
        assert [self.say(client)[1]["mode"] for _ in range(3)] == ["claude", "claude", "rules"]
        assert "used up" in str(self.say(client, "200 g white rice, cooked")[1]["reply"])
        assert len(calls) == 2
