import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("given", "used"),
    [
        (
            "postgresql://u:p@ep-x.neon.tech/db?sslmode=require&channel_binding=require",
            "postgresql+psycopg://u:p@ep-x.neon.tech/db?sslmode=require&channel_binding=require",
        ),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg:///fitness", "postgresql+psycopg:///fitness"),
    ],
)
def test_hosted_database_urls_work_as_pasted(given: str, used: str) -> None:
    assert Settings(database_url=given).database_url == used


def test_origins_are_split_and_trimmed() -> None:
    s = Settings(cors_origins="https://a.com/, https://www.a.com,")
    assert s.allowed_origins == ["https://a.com", "https://www.a.com"]


def test_production_turns_on_secure_cookies_unless_told_otherwise() -> None:
    assert Settings(environment="production", cookie_secure=None).secure_cookies
    assert not Settings(environment="development", cookie_secure=None).secure_cookies
    assert not Settings(environment="production", cookie_secure=False).secure_cookies


def test_a_blank_signup_code_is_no_code() -> None:
    assert Settings(signup_code="  ").signup_code is None


def test_a_vercel_deployment_is_production_unless_told_otherwise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ENVIRONMENT")
    assert not Settings(_env_file=None).production
    monkeypatch.setenv("VERCEL", "1")
    assert Settings(_env_file=None).production
