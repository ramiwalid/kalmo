"""Vercel runs this while building the API (see [tool.vercel.scripts] in pyproject.toml).

It packs the search model, then migrates the production database. If a migration fails, so does
the build, and the version that is live stays live.
"""

import os

from alembic.config import Config

from alembic import command
from app.core.config import BACKEND_DIR
from app.scripts import fetch_model


def main() -> None:
    fetch_model.main()
    if os.environ.get("VERCEL_ENV") != "production":
        print("Not a production build: leaving the database alone")
        return
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("Set DATABASE_URL in Vercel (Settings > Environment Variables).")
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    print("Database is up to date")


if __name__ == "__main__":
    main()
