"""
Keyword (BM25 sparse vector) retrieval using fastembed + Qdrant sparse search.
"""

from app.core.logging import get_logger
from app.rag.qdrant_client import search_sparse

logger = get_logger(__name__)

# Module-level BM25 model — loaded once, reused for all queries
_bm25_model = None


def _get_bm25_model():
    global _bm25_model
    if _bm25_model is None:
        from fastembed import SparseTextEmbedding
        logger.info("bm25_model_loading")
        _bm25_model = SparseTextEmbedding(model_name="Qdrant/bm25")
    return _bm25_model


async def keyword_search(
    query: str,
    top_k: int = 20,
) -> list[dict]:
    """
    Generate a BM25 sparse vector for the query and search Qdrant.
    Returns a list of result dicts with payload and score.
    """
    try:
        model = _get_bm25_model()
        embeddings = list(model.embed([query]))
        if not embeddings:
            return []

        vec = embeddings[0]
        indices = vec.indices.tolist()
        values = vec.values.tolist()

        if not indices:
            return []

        results = await search_sparse(
            indices=indices,
            values=values,
            top_k=top_k,
        )

        output = []
        for point in results:
            item = dict(point.payload or {})
            item["_score"] = point.score
            item["_id"] = str(point.id)
            output.append(item)

        logger.debug("keyword_search_done", query_len=len(query), results=len(output))
        return output

    except Exception as e:
        # BM25 search is best-effort — fall back gracefully
        logger.warning("keyword_search_failed", error=str(e))
        return []
