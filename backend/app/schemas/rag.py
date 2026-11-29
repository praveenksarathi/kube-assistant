"""Pydantic schemas for RAG ingestion and query endpoints."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    source_path: Optional[str] = Field(None, description="Absolute path to a file or directory")
    source_url: Optional[str] = Field(None, description="Git repo URL or web URL")
    version: Optional[str] = Field(None, description="Kubernetes/Helm version tag for this document set")
    recursive: bool = Field(False, description="Recursively ingest a directory")


class IngestionResultResponse(BaseModel):
    total_files: int
    chunks_created: int
    chunks_skipped: int
    files_skipped: int
    errors: List[str]
    succeeded: bool


class RagQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(8, ge=1, le=20)
    cluster_version: Optional[str] = None


class RagQueryResultItem(BaseModel):
    document_name: str
    source_path: str
    source_url: Optional[str]
    section: Optional[str]
    version: Optional[str]
    doc_type: str
    content: str
    rrf_score: float


class RagQueryResponse(BaseModel):
    query: str
    results: List[RagQueryResultItem]


class RagDocumentItem(BaseModel):
    id: str
    source_path: str
    source_url: Optional[str]
    document_name: str
    doc_type: str
    version: Optional[str]
    ingestion_status: str
    chunk_count: int
    ingested_at: Optional[str]


class RagDocumentListResponse(BaseModel):
    documents: List[RagDocumentItem]
    total: int
