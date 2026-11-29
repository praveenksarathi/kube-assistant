"""
System diagnostics endpoint.

GET /api/v1/system/diagnostics — runs all dependency health checks in parallel.
"""

from fastapi import APIRouter

from app.schemas.system import DiagnosticsResponse
from app.services.diagnostics import run_diagnostics

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/diagnostics", response_model=DiagnosticsResponse)
async def get_diagnostics() -> DiagnosticsResponse:
    """
    Run all system diagnostic checks.

    Checks: database, Qdrant, Ollama, disk space, Kubernetes cluster.
    Returns PASS, WARNING, or FAIL for each with actionable detail.
    This endpoint never returns a non-200 status — check `overall_status` in the response.
    """
    return await run_diagnostics()
