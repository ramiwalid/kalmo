import io
import json
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.services import mail


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []

    def send(to: str, subject: str, text: str, html: str) -> None:
        sent.append({"to": to, "text": text, "html": html})

    monkeypatch.setattr(mail, "send", send)
    return sent


def email_of(c: TestClient) -> str:
    return str(c.get("/api/me").json()["email"])


def forgot(c: TestClient, email: str) -> int:
    return c.post("/api/auth/forgot", json={"email": email}).status_code


def reset(c: TestClient, token: str, password: str = "brand new horse") -> int:
    return c.post("/api/auth/reset", json={"token": token, "password": password}).status_code


def login(c: TestClient, email: str, password: str) -> int:
    return c.post("/api/auth/login", json={"email": email, "password": password}).status_code


def token_in(message: dict[str, str]) -> str:
    found = re.search(r"/reset-password#([\w-]+)", message["text"])
    assert found and found[0] in message["html"]
    return found[1]


def test_the_whole_way_round(client: TestClient, outbox: list[dict[str, str]]) -> None:
    email = email_of(client)
    old_device = client.cookies["session"]
    client.cookies.clear()
    assert forgot(client, email.upper()) == 204
    assert [m["to"] for m in outbox] == [email]
    token = token_in(outbox[0])

    assert reset(client, token) == 200
    assert email_of(client) == email  # signed in straight away
    client.cookies.clear()
    assert client.get("/api/me", headers={"cookie": f"session={old_device}"}).status_code == 401
    assert login(client, email, "correct horse") == 401
    assert login(client, email, "brand new horse") == 200
    assert reset(client, token) == 400  # works once


def test_an_unknown_email_gets_the_same_answer(
    client: TestClient, outbox: list[dict[str, str]]
) -> None:
    assert forgot(client, "nobody@example.com") == 204
    assert outbox == []


def test_only_the_newest_link_works_and_only_for_an_hour(
    client: TestClient, outbox: list[dict[str, str]]
) -> None:
    email = email_of(client)
    for _ in range(2):
        forgot(client, email)
    first, second = map(token_in, outbox)
    assert reset(client, first) == 400
    with SessionLocal() as db:
        db.execute(
            text("UPDATE password_resets SET expires_at = :t"),
            {"t": datetime.now(UTC) - timedelta(seconds=1)},
        )
        db.commit()
    assert reset(client, second) == 400
    assert login(client, email, "correct horse") == 200


def test_a_short_password_does_not_use_up_the_link(
    client: TestClient, outbox: list[dict[str, str]]
) -> None:
    forgot(client, email_of(client))
    token = token_in(outbox[0])
    assert reset(client, token, "short") == 422
    assert reset(client, token) == 200


def test_a_reset_lifts_the_lock_from_failed_logins(
    client: TestClient, outbox: list[dict[str, str]]
) -> None:
    email = email_of(client)
    for _ in range(11):
        login(client, email, "wrong horse")
    assert login(client, email, "correct horse") == 429
    forgot(client, email)
    reset(client, token_in(outbox[0]))
    assert login(client, email, "brand new horse") == 200


def test_nobody_can_flood_an_inbox(client: TestClient, outbox: list[dict[str, str]]) -> None:
    email = email_of(client)
    assert [forgot(client, email) for _ in range(5)] == [204] * 4 + [429]
    assert len(outbox) == 4


def test_production_without_an_email_key_says_so(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert forgot(client, email_of(client)) == 503


class TestResend:
    def test_request(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[Any] = []

        def urlopen(request: Any, timeout: float) -> io.BytesIO:
            seen.append(request)
            return io.BytesIO(b"{}")

        monkeypatch.setattr(urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(get_settings(), "resend_api_key", "re_test")
        monkeypatch.setattr(get_settings(), "app_url", "https://kalmo.example/")
        email = email_of(client)
        assert forgot(client, email) == 204
        body = json.loads(seen[0].data)
        assert body["to"] == [email]
        assert "https://kalmo.example/reset-password#" in body["text"]
        assert seen[0].get_header("Authorization") == "Bearer re_test"
        assert seen[0].get_header("User-agent")

    def test_a_refused_email_is_not_reported_as_sent(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def urlopen(*_: Any, **__: Any) -> None:
            raise urllib.error.HTTPError(
                mail.API,
                403,
                "no",
                None,
                io.BytesIO(b"domain is not verified"),  # type: ignore[arg-type]
            )

        monkeypatch.setattr(urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(get_settings(), "resend_api_key", "re_test")
        assert forgot(client, email_of(client)) == 502
