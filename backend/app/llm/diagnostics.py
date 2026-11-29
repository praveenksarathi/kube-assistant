"""
LLM and GPU diagnostics.

Queries Ollama for running model info and VRAM usage.
Falls back to nvidia-smi if Ollama doesn't report VRAM.
"""

import asyncio
import subprocess
from typing import Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.client import get_ollama_client
from app.schemas.models import ModelStatusResponse, ModelInfo

logger = get_logger(__name__)


async def get_model_status() -> ModelStatusResponse:
    """
    Return current model status: loaded model, VRAM usage, available models.
    """
    settings = get_settings()
    client = get_ollama_client()

    # Get available models
    try:
        available = await client.list_models()
        available_names = [m.name for m in available]
    except Exception as e:
        logger.warning("model_list_failed", error=str(e))
        available_names = []

    # Get running models (loaded in VRAM)
    running = await client.get_running_models()
    loaded_model = running[0].get("name") if running else None

    # Estimate VRAM from running models
    vram_used_mb: Optional[int] = None
    vram_free_mb: Optional[int] = None

    if running:
        total_vram = sum(m.get("size_vram", 0) for m in running)
        if total_vram > 0:
            vram_used_mb = total_vram // (1024 * 1024)

    # Try nvidia-smi for free VRAM
    try:
        loop = asyncio.get_event_loop()
        result = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.free,memory.total",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=5
                )
            ),
            timeout=6.0,
        )
        if result.returncode == 0 and result.stdout.strip():
            parts = result.stdout.strip().split(",")
            if len(parts) == 2:
                vram_free_mb = int(parts[0].strip())
                vram_total_mb = int(parts[1].strip())
                if vram_used_mb is None:
                    vram_used_mb = vram_total_mb - vram_free_mb
    except Exception:
        pass

    # Warn if free VRAM is low
    vram_warning = None
    if vram_free_mb is not None and vram_free_mb < 3000:
        vram_warning = (
            f"Only {vram_free_mb} MB VRAM available. "
            "The configured model may not fit. Consider CPU fallback or closing other GPU applications."
        )

    return ModelStatusResponse(
        configured_model=settings.llm_model,
        loaded_model=loaded_model,
        embed_model=settings.embed_model,
        context_length=settings.llm_context_length,
        available_models=available_names,
        vram_used_mb=vram_used_mb,
        vram_free_mb=vram_free_mb,
        gpu_available=vram_free_mb is not None,
        vram_warning=vram_warning,
    )
