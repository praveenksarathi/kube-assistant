"""
Hybrid retrieval orchestrator.

Runs semantic and keyword search concurrently, merges results with RRF,
applies optional version filtering, and returns RetrievedDocument objects
with full metadata for citation.
"""

import asyncio
from typing import Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.retrieval.fusion import reciprocal_rank_fusion
from app.rag.retrieval.keyword import keyword_search
from app.rag.retrieval.semantic import semantic_search

logger = get_logger(__name__)


class RetrievedDocument:
    """A single retrieved chunk with metadata for citation display."""

    def __init__(self, data: dict):
        self.document_id: str = data.get("document_id", "")
        self.source_path: str = data.get("source_path", "")
        self.source_url: str = data.get("source_url", "")
        self.document_name: str = data.get("document_name", "")
        self.doc_type: str = data.get("doc_type", "")
        self.section: str = data.get("section", "")
        self.version: str = data.get("version", "")
        self.content: str = data.get("content", "")
        self.content_hash: str = data.get("content_hash", "")
        self.rrf_score: float = data.get("_rrf_score", 0.0)

    def to_dict(self) -> dict:
        return {
            "document_id": self.document_id,
            "source_path": self.source_path,
            "source_url": self.source_url,
            "document_name": self.document_name,
            "doc_type": self.doc_type,
            "section": self.section,
            "version": self.version,
            "content": self.content,
            "rrf_score": self.rrf_score,
        }

    def version_mismatch_note(self, cluster_version: Optional[str]) -> Optional[str]:
        """
        Return a warning string if doc version differs significantly from cluster version.
        Returns None if no version mismatch or versions are unknown.
        """
        if not self.version or not cluster_version:
            return None
        try:
            doc_parts = [int(x) for x in self.version.split(".")[:2]]
            cluster_parts = [int(x) for x in cluster_version.split(".")[:2]]
            if doc_parts[0] != cluster_parts[0] or abs(doc_parts[1] - cluster_parts[1]) > 2:
                return (
                    f"Note: This documentation is for Kubernetes {self.version}, "
                    f"but your cluster runs {cluster_version}. "
                    "Verify this guidance applies to your version."
                )
        except (ValueError, IndexError):
            pass
        return None


async def retrieve(
    query: str,
    top_k: Optional[int] = None,
    cluster_version: Optional[str] = None,
) -> list[RetrievedDocument]:
    """
    Hybrid retrieval: semantic + keyword search, merged with RRF.

    Args:
        query: the user's question or relevant keywords
        top_k: number of results to return (defaults to RAG_TOP_K_FINAL from settings)
        cluster_version: Kubernetes version of the connected cluster (for version mismatch notes)

    Returns:
        List of RetrievedDocument objects ordered by relevance.
    """
    settings = get_settings()
    top_k = top_k or settings.rag_top_k_final

    # Run semantic and keyword search concurrently
    semantic_results, keyword_results = await asyncio.gather(
        semantic_search(query, top_k=20, version_filter=None),
        keyword_search(query, top_k=20),
        return_exceptions=True,
    )

    # Handle partial failures gracefully
    result_lists = []
    if isinstance(semantic_results, list):
        result_lists.append(semantic_results)
    else:
        logger.warning("semantic_search_failed", error=str(semantic_results))

    if isinstance(keyword_results, list):
        result_lists.append(keyword_results)
    else:
        logger.warning("keyword_search_failed", error=str(keyword_results))

    if not result_lists:
        logger.warning("retrieval_all_failed", query=query[:80])
        return []

    # Merge with RRF
    merged = reciprocal_rank_fusion(result_lists, top_k=top_k)

    # Build RetrievedDocument objects
    documents = [RetrievedDocument(item) for item in merged if item.get("content")]

    logger.info(
        "retrieval_complete",
        query_len=len(query),
        results=len(documents),
        cluster_version=cluster_version,
    )

    return documents
