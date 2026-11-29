"""
Health check endpoint.

GET /api/health — simple liveness check used by Docker healthcheck and load balancers.
Returns 200 immediately if the process is running.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


@router.get("/health", response_model=HealthResponse, tags=["Health"])
async def health() -> HealthResponse:
    """
    Liveness check. Returns 200 if the application process is running.
    Does not check external dependencies — use /api/v1/system/diagnostics for that.
    """
    settings = get_settings()
    return HealthResponse(
        status="ok",
        version="0.1.0",
        environment=settings.environment,
    )
