"""
Reciprocal Rank Fusion (RRF) — merges semantic and keyword result lists.

RRF score for document d:
    score(d) = sum over each result list of 1 / (k + rank_i(d))

where k=60 is the standard constant that dampens the impact of high ranks.

No separate reranker model is used — RRF provides good quality at zero
additional VRAM cost, which matters on a laptop GPU.
"""

from app.core.logging import get_logger

logger = get_logger(__name__)

RRF_K = 60  # standard RRF constant


def reciprocal_rank_fusion(
    result_lists: list[list[dict]],
    top_k: int = 8,
) -> list[dict]:
    """
    Merge multiple ranked result lists using Reciprocal Rank Fusion.

    Each item in each list must have a '_id' field.
    Returns the top_k items sorted by RRF score descending,
    with the original payload preserved.
    """
    scores: dict[str, float] = {}
    items: dict[str, dict] = {}  # id → payload dict

    for result_list in result_lists:
        for rank, item in enumerate(result_list, start=1):
            doc_id = item.get("_id", "")
            if not doc_id:
                continue
            rrf_score = 1.0 / (RRF_K + rank)
            scores[doc_id] = scores.get(doc_id, 0.0) + rrf_score
            # Keep the item payload — prefer the semantic result if duplicate
            if doc_id not in items:
                items[doc_id] = item

    # Sort by RRF score descending
    ranked_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

    results = []
    for doc_id in ranked_ids[:top_k]:
        item = items[doc_id].copy()
        item["_rrf_score"] = scores[doc_id]
        results.append(item)

    logger.debug(
        "rrf_fusion_done",
        input_lists=len(result_lists),
        unique_docs=len(scores),
        returned=len(results),
    )
    return results
