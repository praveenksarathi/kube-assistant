"""
SQLAlchemy async engine and session factory.

The database URL is loaded from settings. The engine is created once
at application startup and shared across all requests.
"""

import os
from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Base class for all ORM models
class Base(DeclarativeBase):
    pass


def _ensure_db_directory(url: str) -> None:
    """Create the directory for a SQLite database file if it does not exist."""
    if url.startswith("sqlite"):
        # Extract the file path from the URL
        # Handles both sqlite:///./path and sqlite+aiosqlite:///./path
        path_part = url.split("///")[-1]
        if path_part and not path_part.startswith(":"):  # exclude :memory:
            db_dir = Path(path_part).parent
            db_dir.mkdir(parents=True, exist_ok=True)


# Module-level engine and session factory — initialised in create_engine_and_session()
_engine = None
_async_session_factory = None


def create_engine_and_session() -> tuple:
    """
    Create the async SQLAlchemy engine and session factory.
    Returns (engine, session_factory).
    Called once at application startup.
    """
    global _engine, _async_session_factory

    settings = get_settings()
    db_url = settings.database_url

    _ensure_db_directory(db_url)

    logger.info("database_engine_creating", url=db_url.split("///")[0] + "///[path]")

    _engine = create_async_engine(
        db_url,
        echo=settings.is_development,  # Log SQL in development
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )

    _async_session_factory = async_sessionmaker(
        _engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    return _engine, _async_session_factory


def get_engine():
    """Return the module-level engine. Must call create_engine_and_session() first."""
    if _engine is None:
        raise RuntimeError("Database engine not initialised. Call create_engine_and_session() first.")
    return _engine


def get_session_factory():
    """Return the session factory. Must call create_engine_and_session() first."""
    if _async_session_factory is None:
        raise RuntimeError("Session factory not initialised. Call create_engine_and_session() first.")
    return _async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an AsyncSession per request.

    Usage:
        async def my_endpoint(db: AsyncSession = Depends(get_db)):
            ...
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
