import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _default_app_url() -> str:
    domain = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
    return f"https://{domain}" if domain else "http://localhost:3000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"), extra="ignore"
    )

    # "production" turns on Secure cookies, hides the API docs and limits sign-ups.
    # It is the default on Vercel, which sets VERCEL.
    environment: Literal["development", "production"] = Field(
        default_factory=lambda: "production" if os.environ.get("VERCEL") else "development"
    )

    # Default: local socket connection as the current OS user.
    database_url: str = "postgresql+psycopg:///fitness"
    # Migrations need a direct connection when database_url goes through a pooler. Neon's Vercel
    # integration sets both.
    database_url_unpooled: str | None = None
    data_dir: Path = BACKEND_DIR / "data"

    # Comma-separated origins whose pages may call this API directly from the browser. The app's
    # own pages don't need it: they call /api on their own domain.
    cors_origins: str = ""
    # People need this code to create an account. Until it is set, production refuses new accounts
    # and development accepts any code.
    signup_code: str | None = None

    # Where the site lives, for links in emails. Vercel provides the project's main domain.
    app_url: str = Field(default_factory=_default_app_url)
    # Password reset emails go out through Resend. Its shared sender only delivers to the Resend
    # account's own address; to reach everyone, verify a domain and set email_from.
    resend_api_key: str | None = None
    email_from: str = "Kalmo <onboarding@resend.dev>"

    # auto: Claude if anthropic_api_key is set, the rule-based parser otherwise.
    # claude: always, with whatever credentials the SDK finds (e.g. `ant auth login`).
    assistant_mode: str = "auto"  # auto | claude | rules
    anthropic_api_key: str | None = Field(
        default=None, validation_alias=AliasChoices("anthropic_api_key", "anthropic_token")
    )
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "low"
    # Per account. Past the daily limit, messages go to the rule-based parser until it resets.
    assistant_per_minute: int = 12
    assistant_per_day: int = 100
    # Across all accounts, which bounds the Claude bill however many people sign up.
    assistant_per_day_total: int = 300

    session_days: int = 90
    cookie_secure: bool | None = None  # default: on in production

    @field_validator("database_url", "database_url_unpooled")
    @classmethod
    def use_psycopg(cls, v: str | None) -> str | None:
        """Neon, Supabase and Railway hand out postgres:// or postgresql:// URLs."""
        scheme, sep, rest = (v or "").partition("://")
        if scheme in ("postgres", "postgresql"):
            return f"postgresql+psycopg{sep}{rest}"
        return v or None

    @field_validator("signup_code", "resend_api_key")
    @classmethod
    def blank_is_unset(cls, v: str | None) -> str | None:
        return (v or "").strip() or None

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @property
    def secure_cookies(self) -> bool:
        return self.production if self.cookie_secure is None else self.cookie_secure

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
