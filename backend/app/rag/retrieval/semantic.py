"""
Semantic (dense vector) retrieval using Qdrant cosine similarity.
"""

from typing import Optional

from app.core.logging import get_logger
from app.llm.embeddings import embed_text
from app.rag.qdrant_client import search_dense

logger = get_logger(__name__)


async def semantic_search(
    query: str,
    top_k: int = 20,
    version_filter: Optional[str] = None,
) -> list[dict]:
    """
    Embed the query and search Qdrant dense vectors.
    Returns a list of result dicts with payload and score.
    """
    query_vector = await embed_text(query)

    results = await search_dense(
        vector=query_vector,
        top_k=top_k,
        version_filter=version_filter,
    )

    output = []
    for point in results:
        item = dict(point.payload or {})
        item["_score"] = point.score
        item["_id"] = str(point.id)
        output.append(item)

    logger.debug("semantic_search_done", query_len=len(query), results=len(output))
    return output
