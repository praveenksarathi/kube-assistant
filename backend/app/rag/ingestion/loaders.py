"""
Document loaders — detect file type and extract plain text.

Supported types: Markdown, plain text, PDF, HTML, YAML, Dockerfile.
Each loader returns (text, detected_doc_type).
"""

import re
from pathlib import Path
from typing import Optional

import yaml

from app.core.logging import get_logger

logger = get_logger(__name__)

DocType = str  # markdown | pdf | html | yaml | dockerfile | text


def detect_doc_type(path: Path) -> DocType:
    """Detect document type from extension and filename."""
    suffix = path.suffix.lower()
    name = path.name.lower()

    if suffix in {".md", ".mdx"}:
        return "markdown"
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".html", ".htm"}:
        return "html"
    if suffix in {".yaml", ".yml"}:
        return "yaml"
    if name == "dockerfile" or name.startswith("dockerfile."):
        return "dockerfile"
    if suffix in {".txt", ".rst"}:
        return "text"
    # Default for unknown extensions
    return "text"


def load_markdown(path: Path) -> str:
    """Load a Markdown file as-is."""
    return path.read_text(encoding="utf-8", errors="replace")


def load_text(path: Path) -> str:
    """Load a plain text file."""
    return path.read_text(encoding="utf-8", errors="replace")


def load_pdf(path: Path) -> str:
    """Extract text from a PDF using pymupdf."""
    try:
        import pymupdf
        doc = pymupdf.open(str(path))
        pages = []
        for page in doc:
            pages.append(page.get_text())
        doc.close()
        return "\n\n".join(pages)
    except ImportError:
        logger.warning("pymupdf_not_installed", path=str(path))
        return f"[PDF extraction unavailable: install pymupdf]\nFile: {path.name}"
    except Exception as e:
        logger.error("pdf_load_error", path=str(path), error=str(e))
        return ""


def load_html(path: Path) -> str:
    """Extract readable text from HTML using BeautifulSoup."""
    try:
        from bs4 import BeautifulSoup
        html = path.read_text(encoding="utf-8", errors="replace")
        soup = BeautifulSoup(html, "lxml")
        # Remove script and style elements
        for tag in soup(["script", "style", "nav", "footer", "aside"]):
            tag.decompose()
        # Get text with reasonable spacing
        text = soup.get_text(separator="\n", strip=True)
        # Collapse excessive blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text
    except ImportError:
        logger.warning("beautifulsoup4_not_installed", path=str(path))
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        logger.error("html_load_error", path=str(path), error=str(e))
        return ""


def load_yaml(path: Path) -> tuple[str, list[dict]]:
    """
    Load a YAML file, returning both the raw text and parsed documents.
    Returns (raw_text, parsed_docs_list).
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    docs = []
    try:
        for doc in yaml.safe_load_all(text):
            if doc is not None:
                docs.append(doc)
    except yaml.YAMLError as e:
        logger.warning("yaml_parse_error", path=str(path), error=str(e))
    return text, docs


def load_dockerfile(path: Path) -> str:
    """Load a Dockerfile as plain text."""
    return path.read_text(encoding="utf-8", errors="replace")


def should_skip_file_path(path: Path) -> bool:
    """Return True if this file path should not be ingested (by path alone)."""
    return should_skip_file(path)


def load_document(path: Path) -> tuple[str, DocType]:
    """
    Load a document and return (text_content, doc_type).
    Main entry point for the ingestion pipeline.
    """
    doc_type = detect_doc_type(path)

    if doc_type == "markdown":
        return load_markdown(path), doc_type
    elif doc_type == "pdf":
        return load_pdf(path), doc_type
    elif doc_type == "html":
        return load_html(path), doc_type
    elif doc_type == "yaml":
        text, _ = load_yaml(path)
        return text, doc_type
    elif doc_type == "dockerfile":
        return load_dockerfile(path), doc_type
    else:
        return load_text(path), doc_type
