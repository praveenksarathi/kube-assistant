"""
RAG document management — list and delete ingested documents.
"""

from sqlalchemy import select, delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.database.models import RagDocument
from app.rag.qdrant_client import delete_by_source_path

logger = get_logger(__name__)


async def list_documents(db: AsyncSession) -> list[RagDocument]:
    """Return all ingested documents ordered by ingestion date."""
    result = await db.execute(
        select(RagDocument).order_by(RagDocument.ingested_at.desc())
    )
    return list(result.scalars().all())


async def get_document(db: AsyncSession, document_id: str) -> RagDocument | None:
    """Return a single document by ID."""
    result = await db.execute(
        select(RagDocument).where(RagDocument.id == document_id)
    )
    return result.scalar_one_or_none()


async def delete_document(db: AsyncSession, document_id: str) -> bool:
    """
    Delete a document from both Qdrant and SQLite.
    Returns True if the document existed and was deleted.
    """
    doc = await get_document(db, document_id)
    if not doc:
        return False

    # Remove all Qdrant vectors for this source path
    await delete_by_source_path(doc.source_path)

    # Remove SQLite record
    await db.execute(
        sql_delete(RagDocument).where(RagDocument.id == document_id)
    )
    await db.flush()

    logger.info("rag_document_deleted", document_id=document_id, source_path=doc.source_path)
    return True
