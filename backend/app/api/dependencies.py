"""
FastAPI dependency injection helpers.

Centralises common dependencies (database session, settings, etc.)
so route handlers stay focused on business logic.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.engine import get_db
from app.core.config import Settings, get_settings

# Type aliases for use in route signatures
DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
