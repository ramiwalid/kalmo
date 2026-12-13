from logging.config import fileConfig

import app.models.tables  # noqa: F401  (registers the tables)
from alembic import context
from app.core.db import Base, engine

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
