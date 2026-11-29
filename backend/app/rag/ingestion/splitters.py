"""
Text splitters — divide documents into chunks suitable for embedding.

Each splitter is tuned for a specific document type to produce
semantically meaningful chunks.
"""

import re
from dataclasses import dataclass
from typing import Optional

import yaml

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Chunk:
    content: str
    section: Optional[str] = None  # heading or section above this chunk
    chunk_index: int = 0


def _split_recursive(text: str, chunk_size: int = 1000, overlap: int = 100) -> list[str]:
    """
    Recursively split text on paragraph boundaries, then sentences,
    then characters. Produces chunks up to chunk_size with overlap.
    """
    if len(text) <= chunk_size:
        return [text]

    # Try splitting on double newlines first
    separators = ["\n\n", "\n", ". ", " ", ""]
    for sep in separators:
        if sep and sep in text:
            parts = text.split(sep)
            chunks = []
            current = ""
            for part in parts:
                candidate = current + (sep if current else "") + part
                if len(candidate) <= chunk_size:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    # Start new chunk with overlap
                    if overlap > 0 and len(current) > overlap:
                        current = current[-overlap:] + (sep if sep.strip() else " ") + part
                    else:
                        current = part
            if current:
                chunks.append(current)
            if chunks:
                return [c for c in chunks if c.strip()]

    # Hard split as last resort
    return [text[i:i+chunk_size] for i in range(0, len(text), chunk_size - overlap)]


def split_markdown(text: str) -> list[Chunk]:
    """
    Split Markdown by headings first, then recursively split large sections.
    Each chunk carries the heading it belongs to as metadata.
    """
    chunks: list[Chunk] = []
    heading_pattern = re.compile(r"^(#{1,3})\s+(.+)$", re.MULTILINE)
    matches = list(heading_pattern.finditer(text))

    if not matches:
        # No headings — split recursively
        for i, content in enumerate(_split_recursive(text, 1000, 100)):
            if content.strip():
                chunks.append(Chunk(content=content.strip(), chunk_index=i))
        return chunks

    # Split on heading boundaries
    sections: list[tuple[str, str]] = []  # (heading_text, section_content)
    for i, match in enumerate(matches):
        heading = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        section_text = text[start:end].strip()
        if section_text:
            sections.append((heading, section_text))

    # Also capture text before the first heading
    if matches[0].start() > 0:
        preamble = text[:matches[0].start()].strip()
        if preamble:
            sections.insert(0, ("Introduction", preamble))

    idx = 0
    for heading, section in sections:
        sub_chunks = _split_recursive(section, 1000, 100)
        for content in sub_chunks:
            if content.strip():
                chunks.append(Chunk(content=content.strip(), section=heading, chunk_index=idx))
                idx += 1

    return chunks


def split_yaml(text: str) -> list[Chunk]:
    """
    Split YAML by document boundaries (---).
    Each Kubernetes resource becomes one chunk.
    """
    chunks: list[Chunk] = []
    documents = re.split(r"^---\s*$", text, flags=re.MULTILINE)

    for i, doc in enumerate(documents):
        doc = doc.strip()
        if not doc:
            continue

        # Try to extract kind and name for the section label
        section = None
        try:
            parsed = yaml.safe_load(doc)
            if isinstance(parsed, dict):
                kind = parsed.get("kind", "")
                name = parsed.get("metadata", {}).get("name", "") if isinstance(parsed.get("metadata"), dict) else ""
                if kind:
                    section = f"{kind}/{name}" if name else kind
        except Exception:
            pass

        # YAML chunks are not further split — one resource = one chunk
        chunks.append(Chunk(content=doc, section=section, chunk_index=i))

    return chunks


def split_dockerfile(text: str) -> list[Chunk]:
    """
    Split a Dockerfile into logical groups of instructions.
    Groups: FROM block, RUN blocks, COPY/ADD blocks, final config.
    """
    lines = text.splitlines()
    chunks: list[Chunk] = []
    current_lines: list[str] = []
    current_section = "Dockerfile"
    idx = 0

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            current_lines.append(line)
            continue

        instruction = stripped.split()[0].upper()

        # Start a new chunk on major instruction boundaries
        if instruction in {"FROM", "RUN", "COPY", "ADD"} and current_lines:
            content = "\n".join(current_lines).strip()
            if content:
                chunks.append(Chunk(content=content, section=current_section, chunk_index=idx))
                idx += 1
            current_lines = []
            current_section = instruction

        current_lines.append(line)

    if current_lines:
        content = "\n".join(current_lines).strip()
        if content:
            chunks.append(Chunk(content=content, section=current_section, chunk_index=idx))

    return chunks if chunks else [Chunk(content=text.strip(), section="Dockerfile", chunk_index=0)]


def split_text(text: str) -> list[Chunk]:
    """Generic text splitter."""
    chunks = []
    for i, content in enumerate(_split_recursive(text, 800, 80)):
        if content.strip():
            chunks.append(Chunk(content=content.strip(), chunk_index=i))
    return chunks


def split_document(text: str, doc_type: str) -> list[Chunk]:
    """
    Route to the appropriate splitter based on document type.
    Main entry point for the ingestion pipeline.
    """
    if doc_type == "markdown":
        return split_markdown(text)
    elif doc_type == "yaml":
        return split_yaml(text)
    elif doc_type == "dockerfile":
        return split_dockerfile(text)
    else:
        return split_text(text)
