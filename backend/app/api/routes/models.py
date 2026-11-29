"""
Model status and listing endpoints.

GET /api/v1/models        — list all available Ollama models
GET /api/v1/models/status — active model, VRAM usage, context config
"""

from fastapi import APIRouter

from app.llm.client import get_ollama_client
from app.llm.diagnostics import get_model_status
from app.schemas.models import ModelInfo, ModelListResponse, ModelStatusResponse

router = APIRouter(prefix="/models", tags=["Models"])


@router.get("", response_model=ModelListResponse)
async def list_models() -> ModelListResponse:
    """List all models currently available in Ollama."""
    client = get_ollama_client()
    models = await client.list_models()
    return ModelListResponse(
        models=[ModelInfo(name=m.name, size=m.size, modified=m.modified) for m in models]
    )


@router.get("/status", response_model=ModelStatusResponse)
async def model_status() -> ModelStatusResponse:
    """
    Return the currently configured and loaded model, VRAM usage, and context settings.
    Use this to verify the model is loaded and VRAM is sufficient before starting a chat.
    """
    return await get_model_status()
