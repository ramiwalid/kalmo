from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"), extra="ignore"
    )

    # Default: local socket connection as the current OS user.
    database_url: str = "postgresql+psycopg:///fitness"
    data_dir: Path = BACKEND_DIR / "data"

    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # auto: Claude if anthropic_api_key is set, the rule-based parser otherwise.
    # claude: always, with whatever credentials the SDK finds (e.g. `ant auth login`).
    assistant_mode: str = "auto"  # auto | claude | rules
    anthropic_api_key: str | None = Field(
        default=None, validation_alias=AliasChoices("anthropic_api_key", "anthropic_token")
    )
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "low"

    session_days: int = 90
    cookie_secure: bool = False  # set true behind HTTPS


@lru_cache
def get_settings() -> Settings:
    return Settings()
