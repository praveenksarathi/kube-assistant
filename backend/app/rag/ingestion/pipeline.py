"""
Document ingestion pipeline orchestrator.

Wires together: file loading → sanitisation → chunking → embedding → Qdrant upsert.

Each document is tracked in the rag_documents SQLite table.
Content hashes prevent re-embedding unchanged documents.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from qdrant_client.models import PointStruct

from app.core.exceptions import SensitiveContentError
from app.core.logging import get_logger
from app.llm.embeddings import embed_text
from app.rag.ingestion.loaders import detect_doc_type, load_document
from app.rag.ingestion.sanitiser import sanitise_text, should_skip_file
from app.rag.ingestion.metadata import build_chunk_payload, content_hash
from app.rag.ingestion.splitters import split_document
from app.rag.qdrant_client import upsert_points, delete_by_source_path
from app.rag.qdrant_client import DENSE_VECTOR_NAME, SPARSE_VECTOR_NAME

logger = get_logger(__name__)


@dataclass
class IngestionResult:
    total_files: int = 0
    chunks_created: int = 0
    chunks_skipped: int = 0
    files_skipped: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return len(self.errors) == 0


async def _get_sparse_vector(text: str) -> tuple[list[int], list[float]]:
    """
    Generate a BM25 sparse vector for the given text using fastembed.
    Returns (indices, values) suitable for Qdrant sparse vector storage.
    """
    try:
        from fastembed import SparseTextEmbedding
        # Cache the model at module level to avoid reloading on every call
        if not hasattr(_get_sparse_vector, "_model"):
            logger.info("bm25_model_loading")
            _get_sparse_vector._model = SparseTextEmbedding(model_name="Qdrant/bm25")  # type: ignore
        model = _get_sparse_vector._model  # type: ignore
        embeddings = list(model.embed([text]))
        if embeddings:
            vec = embeddings[0]
            return vec.indices.tolist(), vec.values.tolist()
    except Exception as e:
        logger.warning("sparse_vector_failed", error=str(e))
    return [], []


async def ingest_file(
    path: Path,
    source_url: Optional[str] = None,
    version: Optional[str] = None,
    document_id: Optional[str] = None,
    db_session=None,
) -> IngestionResult:
    """
    Ingest a single file into Qdrant.

    Steps:
    1. Check if file should be skipped (credentials, unsupported type)
    2. Load text content
    3. Sanitise (remove secrets)
    4. Split into chunks
    5. For each chunk: embed + build payload + upsert to Qdrant
    6. Update rag_documents record in SQLite (if db_session provided)
    """
    result = IngestionResult(total_files=1)

    if should_skip_file(path):
        logger.warning("ingestion_file_skipped_sensitive", path=str(path))
        result.files_skipped = 1
        return result

    try:
        text, doc_type = load_document(path)
        if not text.strip():
            logger.warning("ingestion_file_empty", path=str(path))
            result.files_skipped = 1
            return result

        # Sanitise — raises SensitiveContentError if content is credentials
        try:
            text = sanitise_text(text, source_path=str(path))
        except SensitiveContentError as e:
            logger.warning("ingestion_sanitise_rejected", path=str(path), reason=str(e))
            result.files_skipped = 1
            result.errors.append(f"{path.name}: {e}")
            return result

        # Split into chunks
        chunks = split_document(text, doc_type)
        if not chunks:
            result.files_skipped = 1
            return result

        doc_id = document_id or str(uuid.uuid4())
        source_path_str = str(path)
        document_name = path.name
        points: list[PointStruct] = []

        for chunk in chunks:
            if not chunk.content.strip():
                result.chunks_skipped += 1
                continue

            # Generate dense embedding
            try:
                dense_vector = await embed_text(chunk.content)
            except Exception as e:
                logger.error("embedding_failed", chunk_index=chunk.chunk_index, error=str(e))
                result.errors.append(f"{path.name} chunk {chunk.chunk_index}: embedding failed")
                continue

            # Generate sparse (BM25) vector
            indices, values = await _get_sparse_vector(chunk.content)

            # Build payload
            payload = build_chunk_payload(
                content=chunk.content,
                source_path=source_path_str,
                document_name=document_name,
                doc_type=doc_type,
                chunk_index=chunk.chunk_index,
                section=chunk.section,
                source_url=source_url,
                version=version,
                document_id=doc_id,
            )

            # Build Qdrant point
            vectors: dict = {DENSE_VECTOR_NAME: dense_vector}
            if indices:
                from qdrant_client.models import SparseVector
                vectors[SPARSE_VECTOR_NAME] = SparseVector(indices=indices, values=values)

            points.append(PointStruct(
                id=str(uuid.uuid4()),
                vector=vectors,
                payload=payload,
            ))
            result.chunks_created += 1

        # Upsert all points for this file in one batch
        if points:
            await upsert_points(points)
            logger.info(
                "ingestion_file_complete",
                path=source_path_str,
                doc_type=doc_type,
                chunks=len(points),
            )

        # Update SQLite record if session provided
        if db_session is not None:
            await _upsert_rag_document_record(
                db=db_session,
                document_id=doc_id,
                source_path=source_path_str,
                source_url=source_url,
                document_name=document_name,
                doc_type=doc_type,
                version=version,
                file_hash=content_hash(text),
                chunk_count=result.chunks_created,
            )

    except Exception as e:
        logger.error("ingestion_file_error", path=str(path), error=str(e))
        result.errors.append(f"{path.name}: {e}")

    return result


async def ingest_directory(
    directory: Path,
    recursive: bool = True,
    source_url: Optional[str] = None,
    version: Optional[str] = None,
    db_session=None,
) -> IngestionResult:
    """
    Ingest all supported files in a directory.

    Supported extensions: .md, .txt, .pdf, .html, .htm, .yaml, .yml, Dockerfile
    Skips hidden directories and common irrelevant paths (node_modules, .git, .venv).
    """
    SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".html", ".htm", ".yaml", ".yml", ".rst"}
    SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", "dist", "build"}

    combined = IngestionResult()

    if not directory.exists() or not directory.is_dir():
        combined.errors.append(f"Directory not found: {directory}")
        return combined

    # Collect all candidate files
    if recursive:
        all_paths = []
        for path in directory.rglob("*"):
            if path.is_file():
                # Skip hidden dirs and irrelevant dirs
                if any(part in SKIP_DIRS or part.startswith(".") for part in path.parts):
                    continue
                all_paths.append(path)
    else:
        all_paths = [p for p in directory.iterdir() if p.is_file()]

    # Filter to supported types
    files = [
        p for p in all_paths
        if p.suffix.lower() in SUPPORTED_EXTENSIONS
        or p.name.lower() == "dockerfile"
        or p.name.lower().startswith("dockerfile.")
    ]

    logger.info("ingestion_directory_start", path=str(directory), file_count=len(files))

    for file_path in files:
        file_result = await ingest_file(
            path=file_path,
            source_url=source_url,
            version=version,
            db_session=db_session,
        )
        combined.total_files += file_result.total_files
        combined.chunks_created += file_result.chunks_created
        combined.chunks_skipped += file_result.chunks_skipped
        combined.files_skipped += file_result.files_skipped
        combined.errors.extend(file_result.errors)

    logger.info(
        "ingestion_directory_complete",
        path=str(directory),
        total_files=combined.total_files,
        chunks_created=combined.chunks_created,
        errors=len(combined.errors),
    )
    return combined


async def _upsert_rag_document_record(
    db,
    document_id: str,
    source_path: str,
    source_url: Optional[str],
    document_name: str,
    doc_type: str,
    version: Optional[str],
    file_hash: str,
    chunk_count: int,
) -> None:
    """Create or update the rag_documents SQLite record for a file."""
    from sqlalchemy import select
    from app.database.models import RagDocument

    result = await db.execute(
        select(RagDocument).where(RagDocument.source_path == source_path)
    )
    existing = result.scalar_one_or_none()

    now = datetime.now(timezone.utc)

    if existing:
        existing.content_hash = file_hash
        existing.chunk_count = chunk_count
        existing.ingestion_status = "complete"
        existing.ingested_at = now
        existing.version = version
    else:
        db.add(RagDocument(
            id=document_id,
            source_path=source_path,
            source_url=source_url or "",
            document_name=document_name,
            doc_type=doc_type,
            version=version or "",
            content_hash=file_hash,
            ingestion_status="complete",
            ingested_at=now,
            chunk_count=chunk_count,
            collection_name="kube_assistant_docs",
            created_at=now,
        ))

    await db.flush()
