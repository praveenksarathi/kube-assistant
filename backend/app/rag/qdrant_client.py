"""
Qdrant client wrapper.

Creates and manages the kube_assistant_docs collection with:
- Dense vectors (768-dim, Nomic Embed Text)
- Sparse vectors (BM25 for keyword search)
- Payload indexes for filtering by doc_type, version, source_path
"""

from typing import Optional
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    SparseVectorParams,
    SparseIndexParams,
    PointStruct,
    ScoredPoint,
    Filter,
    FieldCondition,
    MatchValue,
    PayloadSchemaType,
)

from app.core.config import get_settings
from app.core.exceptions import QdrantUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "sparse"
VECTOR_SIZE = 768  # nomic-embed-text output dimension

_client: Optional[AsyncQdrantClient] = None


def get_qdrant_client() -> AsyncQdrantClient:
    """Return the module-level Qdrant async client singleton."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = AsyncQdrantClient(
            url=settings.qdrant_url,
            timeout=30,
            check_compatibility=False,
        )
    return _client


async def ensure_collection_exists() -> None:
    """
    Create the Qdrant collection if it does not exist.
    Safe to call on every startup — no-op if collection already exists.
    """
    settings = get_settings()
    client = get_qdrant_client()
    collection_name = settings.qdrant_collection

    try:
        collections = await client.get_collections()
        existing = [c.name for c in collections.collections]

        if collection_name in existing:
            logger.info("qdrant_collection_exists", collection=collection_name)
            return

        logger.info("qdrant_collection_creating", collection=collection_name)
        await client.create_collection(
            collection_name=collection_name,
            vectors_config={
                DENSE_VECTOR_NAME: VectorParams(
                    size=VECTOR_SIZE,
                    distance=Distance.COSINE,
                ),
            },
            sparse_vectors_config={
                SPARSE_VECTOR_NAME: SparseVectorParams(
                    index=SparseIndexParams(on_disk=False),
                ),
            },
        )

        # Create payload indexes for efficient filtering
        for field in ["doc_type", "version", "source_path"]:
            await client.create_payload_index(
                collection_name=collection_name,
                field_name=field,
                field_schema=PayloadSchemaType.KEYWORD,
            )

        logger.info("qdrant_collection_created", collection=collection_name)

    except Exception as e:
        raise QdrantUnavailableError(f"Failed to initialise Qdrant collection: {e}") from e


async def upsert_points(points: list[PointStruct]) -> None:
    """Upsert a batch of points into the collection."""
    settings = get_settings()
    client = get_qdrant_client()
    await client.upsert(
        collection_name=settings.qdrant_collection,
        points=points,
        wait=True,
    )
    logger.debug("qdrant_upserted", count=len(points))


async def search_dense(
    vector: list[float],
    top_k: int = 20,
    version_filter: Optional[str] = None,
) -> list[ScoredPoint]:
    """Search using dense (semantic) vectors."""
    settings = get_settings()
    client = get_qdrant_client()

    from qdrant_client.models import NamedVector, QueryRequest

    query_filter = None
    if version_filter:
        query_filter = Filter(
            must=[FieldCondition(key="version", match=MatchValue(value=version_filter))]
        )

    results = await client.query_points(
        collection_name=settings.qdrant_collection,
        query=vector,
        using=DENSE_VECTOR_NAME,
        limit=top_k,
        query_filter=query_filter,
        with_payload=True,
    )
    return results.points


async def search_sparse(
    indices: list[int],
    values: list[float],
    top_k: int = 20,
) -> list[ScoredPoint]:
    """Search using sparse (BM25) vectors."""
    settings = get_settings()
    client = get_qdrant_client()

    from qdrant_client.models import SparseVector

    results = await client.query_points(
        collection_name=settings.qdrant_collection,
        query=SparseVector(indices=indices, values=values),
        using=SPARSE_VECTOR_NAME,
        limit=top_k,
        with_payload=True,
    )
    return results.points


async def delete_by_source_path(source_path: str) -> int:
    """Delete all points with a matching source_path payload field."""
    settings = get_settings()
    client = get_qdrant_client()

    result = await client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=Filter(
            must=[FieldCondition(key="source_path", match=MatchValue(value=source_path))]
        ),
        wait=True,
    )
    logger.info("qdrant_deleted_by_source", source_path=source_path)
    return 1  # deleted (Qdrant doesn't return count for filter deletes)


async def qdrant_health() -> bool:
    """Return True if Qdrant is reachable."""
    try:
        client = get_qdrant_client()
        await client.get_collections()
        return True
    except Exception:
        return False
