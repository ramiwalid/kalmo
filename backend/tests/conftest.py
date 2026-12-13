"""Integration tests run against a separate Postgres database, never the dev one."""

import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg:///fitness_test"
)
os.environ["ASSISTANT_MODE"] = "rules"
os.environ["ANTHROPIC_API_KEY"] = ""
