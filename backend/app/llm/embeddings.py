"""
Embedding client using Nomic Embed Text via Ollama.

Embeddings are generated sequentially (never concurrently) to avoid
competing with LLM inference for VRAM.

An LRU cache avoids re-embedding identical text chunks during bulk ingestion.
"""

import hashlib
from functools import lru_cache
from typing import Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.client import get_ollama_client

logger = get_logger(__name__)

# Expected embedding dimension for nomic-embed-text
EMBEDDING_DIM = 768

# In-memory LRU cache for embeddings keyed by (model, text_hash)
# 512 entries ~ 512 * 768 * 4 bytes ≈ 1.5 MB — negligible
_embedding_cache: dict[str, list[float]] = {}
_MAX_CACHE_SIZE = 512


def _cache_key(model: str, text: str) -> str:
    text_hash = hashlib.sha256(text.encode()).hexdigest()[:16]
    return f"{model}:{text_hash}"


async def embed_text(text: str, model: Optional[str] = None) -> list[float]:
    """
    Generate an embedding vector for a single text string.

    Returns a list of EMBEDDING_DIM floats.
    Results are cached by content hash to avoid redundant Ollama calls.
    """
    settings = get_settings()
    model = model or settings.embed_model

    key = _cache_key(model, text)
    if key in _embedding_cache:
        logger.debug("embedding_cache_hit", key=key[:20])
        return _embedding_cache[key]

    client = get_ollama_client()
    vector = await client.embed(model=model, text=text)

    if not vector:
        raise ValueError(f"Ollama returned empty embedding for model {model!r}")

    # Trim cache if at capacity (simple FIFO eviction)
    if len(_embedding_cache) >= _MAX_CACHE_SIZE:
        oldest_key = next(iter(_embedding_cache))
        del _embedding_cache[oldest_key]

    _embedding_cache[key] = vector
    logger.debug("embedding_generated", model=model, dim=len(vector))
    return vector


async def embed_batch(texts: list[str], model: Optional[str] = None) -> list[list[float]]:
    """
    Generate embedding vectors for a list of texts.

    Calls are made sequentially to avoid VRAM contention with LLM inference.
    Returns a list of vectors in the same order as the input texts.
    """
    settings = get_settings()
    model = model or settings.embed_model

    results = []
    for i, text in enumerate(texts):
        vector = await embed_text(text, model=model)
        results.append(vector)
        if (i + 1) % 10 == 0:
            logger.debug("embedding_batch_progress", done=i + 1, total=len(texts))

    logger.info("embedding_batch_complete", count=len(texts), model=model)
    return results


def clear_embedding_cache() -> None:
    """Clear the in-memory embedding cache. Used in tests."""
    _embedding_cache.clear()
