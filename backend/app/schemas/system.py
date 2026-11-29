"""Pydantic schemas for the system diagnostics endpoint."""

from typing import List, Literal, Optional
from pydantic import BaseModel


class DiagnosticCheck(BaseModel):
    name: str
    status: Literal["PASS", "WARNING", "FAIL"]
    message: str
    detail: Optional[str] = None


class GpuInfo(BaseModel):
    available: bool
    name: Optional[str] = None
    vram_total_mb: Optional[int] = None
    vram_free_mb: Optional[int] = None
    vram_used_mb: Optional[int] = None


class DiagnosticsResponse(BaseModel):
    overall_status: Literal["healthy", "degraded", "unhealthy"]
    checks: List[DiagnosticCheck]
    gpu_info: Optional[GpuInfo] = None
    recommendations: List[str] = []
