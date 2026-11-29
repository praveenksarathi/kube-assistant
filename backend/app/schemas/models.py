"""Pydantic schemas for model status and configuration endpoints."""

from typing import List, Optional
from pydantic import BaseModel


class ModelInfo(BaseModel):
    name: str
    size: int = 0
    modified: str = ""


class ModelListResponse(BaseModel):
    models: List[ModelInfo]


class ModelStatusResponse(BaseModel):
    configured_model: str
    loaded_model: Optional[str] = None
    embed_model: str
    context_length: int
    available_models: List[str]
    vram_used_mb: Optional[int] = None
    vram_free_mb: Optional[int] = None
    gpu_available: bool = False
    vram_warning: Optional[str] = None
