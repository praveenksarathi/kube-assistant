"""
Metadata extraction and attachment for RAG chunks.
"""

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


# Patterns to extract Kubernetes version from filenames/paths
_VERSION_PATTERNS = [
    re.compile(r"v(\d+\.\d+(?:\.\d+)?)"),
    re.compile(r"kubernetes[_-](\d+\.\d+)"),
    re.compile(r"(\d+\.\d+)[_-]"),
]


def extract_version(source_path: str) -> Optional[str]:
    """Try to extract a Kubernetes version string from the source path."""
    for pattern in _VERSION_PATTERNS:
        match = pattern.search(source_path)
        if match:
            return match.group(1)
    return None


def content_hash(text: str) -> str:
    """Return a SHA-256 hex digest of the text content."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_chunk_payload(
    content: str,
    source_path: str,
    document_name: str,
    doc_type: str,
    chunk_index: int,
    section: Optional[str] = None,
    source_url: Optional[str] = None,
    version: Optional[str] = None,
    document_id: Optional[str] = None,
) -> dict:
    """
    Build the Qdrant payload dict for a single chunk.
    This becomes the metadata stored alongside each vector.
    """
    version = version or extract_version(source_path)
    return {
        "document_id": document_id or "",
        "source_path": source_path,
        "source_url": source_url or "",
        "document_name": document_name,
        "doc_type": doc_type,
        "section": section or "",
        "version": version or "",
        "content_hash": content_hash(content),
        "ingested_at": datetime.now(timezone.utc).isoformat(),
        "chunk_index": chunk_index,
        "content": content,
    }
