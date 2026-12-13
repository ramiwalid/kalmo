"""Integration tests run against a separate Postgres database, never the dev one."""

import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg:///fitness_test"
)
os.environ["ASSISTANT_MODE"] = "rules"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["ENVIRONMENT"] = "development"
os.environ["SIGNUP_CODE"] = "let-me-in"
os.environ["RESEND_API_KEY"] = ""  # never send real email
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["CORS_ORIGINS"] = "https://app.example, https://www.app.example"
