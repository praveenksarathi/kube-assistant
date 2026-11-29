"""Alembic environment configuration for async SQLite."""

import asyncio
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# ---------------------------------------------------------------------------
# Path setup — make the backend package importable regardless of cwd
# ---------------------------------------------------------------------------
_backend_dir = Path(__file__).resolve().parents[3]  # backend/
sys.path.insert(0, str(_backend_dir))

# ---------------------------------------------------------------------------
# Locate and load the .env file explicitly before importing app code.
# This ensures DATABASE_URL is in os.environ even when alembic is run from
# inside the backend/ subdirectory.
# ---------------------------------------------------------------------------
def _load_env_file() -> None:
    """Walk up from the backend dir to find and load the .env file."""
    current = _backend_dir
    for _ in range(4):
        candidate = current / ".env"
        if candidate.exists():
            with open(candidate) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, _, value = line.partition("=")
                        # Only set if not already in environment
                        if key.strip() not in os.environ:
                            os.environ[key.strip()] = value.strip()
            return
        current = current.parent

_load_env_file()

# ---------------------------------------------------------------------------
# Now import app code (settings will find the .env values in os.environ)
# ---------------------------------------------------------------------------
from app.core.config import get_settings  # noqa: E402
from app.database.engine import Base      # noqa: E402
import app.database.models                # noqa: F401, E402

config = context.config
settings = get_settings()

# Override the sqlalchemy.url from alembic.ini with the application setting
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in offline mode (no DB connection required)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,  # Required for SQLite ALTER TABLE support
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,  # Required for SQLite ALTER TABLE support
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations using an async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in online mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
