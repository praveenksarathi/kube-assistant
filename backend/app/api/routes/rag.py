"""
RAG document ingestion and query endpoints.

POST   /api/v1/rag/ingest        — ingest a file or directory
POST   /api/v1/rag/query         — direct RAG query (debug/admin)
GET    /api/v1/rag/documents     — list all ingested documents
GET    /api/v1/rag/documents/{id} — get document detail
DELETE /api/v1/rag/documents/{id} — delete document and its vectors
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.dependencies import DbSession
from app.core.logging import get_logger
from app.rag.documents import delete_document, get_document, list_documents
from app.rag.ingestion.pipeline import ingest_directory, ingest_file
from app.rag.retrieval.retriever import retrieve
from app.schemas.rag import (
    IngestRequest,
    IngestionResultResponse,
    RagDocumentItem,
    RagDocumentListResponse,
    RagQueryRequest,
    RagQueryResponse,
    RagQueryResultItem,
)

router = APIRouter(prefix="/rag", tags=["RAG"])
logger = get_logger(__name__)


@router.post("/ingest", response_model=IngestionResultResponse)
async def ingest(request: IngestRequest, db: DbSession) -> IngestionResultResponse:
    """
    Ingest a local file or directory into the vector database.

    - `source_path`: absolute Linux path to a file or directory (required if no source_url)
    - `recursive`: set to true to ingest all supported files in a directory tree
    - `version`: optional Kubernetes/Helm version tag for version-aware retrieval
    """
    if not request.source_path and not request.source_url:
        raise HTTPException(status_code=400, detail="Either source_path or source_url is required")

    if request.source_path:
        path = Path(request.source_path)
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {request.source_path}")

        if path.is_dir():
            result = await ingest_directory(
                directory=path,
                recursive=request.recursive,
                source_url=request.source_url,
                version=request.version,
                db_session=db,
            )
        else:
            result = await ingest_file(
                path=path,
                source_url=request.source_url,
                version=request.version,
                db_session=db,
            )

        await db.commit()

        logger.info(
            "ingest_complete",
            source=request.source_path,
            chunks=result.chunks_created,
            errors=len(result.errors),
        )

        return IngestionResultResponse(
            total_files=result.total_files,
            chunks_created=result.chunks_created,
            chunks_skipped=result.chunks_skipped,
            files_skipped=result.files_skipped,
            errors=result.errors,
            succeeded=result.succeeded,
        )

    raise HTTPException(status_code=400, detail="source_url ingestion not yet implemented")


@router.post("/query", response_model=RagQueryResponse)
async def query_rag(request: RagQueryRequest) -> RagQueryResponse:
    """
    Direct RAG query for debugging and administration.
    Returns the top matching chunks with metadata.
    """
    docs = await retrieve(
        query=request.query,
        top_k=request.top_k,
        cluster_version=request.cluster_version,
    )

    return RagQueryResponse(
        query=request.query,
        results=[
            RagQueryResultItem(
                document_name=d.document_name,
                source_path=d.source_path,
                source_url=d.source_url or None,
                section=d.section or None,
                version=d.version or None,
                doc_type=d.doc_type,
                content=d.content[:500],  # truncate for API response
                rrf_score=d.rrf_score,
            )
            for d in docs
        ],
    )


@router.get("/documents", response_model=RagDocumentListResponse)
async def list_rag_documents(db: DbSession) -> RagDocumentListResponse:
    """List all documents that have been ingested into the vector database."""
    documents = await list_documents(db)
    return RagDocumentListResponse(
        documents=[
            RagDocumentItem(
                id=d.id,
                source_path=d.source_path,
                source_url=d.source_url or None,
                document_name=d.document_name,
                doc_type=d.doc_type,
                version=d.version or None,
                ingestion_status=d.ingestion_status,
                chunk_count=d.chunk_count,
                ingested_at=d.ingested_at.isoformat() if d.ingested_at else None,
            )
            for d in documents
        ],
        total=len(documents),
    )


@router.get("/documents/{document_id}", response_model=RagDocumentItem)
async def get_rag_document(document_id: str, db: DbSession) -> RagDocumentItem:
    """Get details of a specific ingested document."""
    doc = await get_document(db, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return RagDocumentItem(
        id=doc.id,
        source_path=doc.source_path,
        source_url=doc.source_url or None,
        document_name=doc.document_name,
        doc_type=doc.doc_type,
        version=doc.version or None,
        ingestion_status=doc.ingestion_status,
        chunk_count=doc.chunk_count,
        ingested_at=doc.ingested_at.isoformat() if doc.ingested_at else None,
    )


@router.delete("/documents/{document_id}", status_code=204)
async def delete_rag_document(document_id: str, db: DbSession) -> None:
    """Delete a document and all its vector embeddings from Qdrant."""
    deleted = await delete_document(db, document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
    await db.commit()
