"""
Content sanitiser — strips credentials and secrets before ingestion.

Any file or chunk that matches a secret pattern is either stripped (YAML)
or rejected entirely (PEM keys, .env credential files).
"""

import re
from pathlib import Path

from app.core.exceptions import SensitiveContentError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Patterns that indicate a file contains raw credentials
_REJECT_PATTERNS = [
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"-----BEGIN CERTIFICATE-----"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9\-._~+/]{20,}"),
]

# File names/patterns that should never be ingested
_SKIP_FILENAMES = {".env", "*.pem", "*.key", "*.pfx", "*.p12", "*.crt", "*.cer"}

# Env var names that look like credentials
_CREDENTIAL_VAR_NAMES = re.compile(
    r"(?i)(password|secret|token|api_key|private_key|access_key|auth_key)\s*=\s*\S{4,}"
)

# YAML keys to strip when inside a Kubernetes Secret
_SECRET_YAML_KEYS = {"data", "stringData"}


def should_skip_file(path: Path) -> bool:
    """Return True if this file should not be ingested at all."""
    name = path.name.lower()
    if name in _SKIP_FILENAMES:
        return True
    if path.suffix.lower() in {".pem", ".key", ".pfx", ".p12", ".crt", ".cer", ".der"}:
        return True
    if name == ".env":
        return True
    return False


def sanitise_text(text: str, source_path: str = "") -> str:
    """
    Sanitise text content before chunking.

    Raises SensitiveContentError if the content is primarily credentials.
    Returns sanitised text with sensitive lines removed.
    """
    # Check for PEM keys — reject the whole file
    for pattern in _REJECT_PATTERNS:
        if pattern.search(text):
            raise SensitiveContentError(
                f"File {source_path!r} contains sensitive credential content "
                f"(matched: {pattern.pattern[:40]}). Skipping ingestion."
            )

    # Remove lines that look like credential assignments in .env-style files
    lines = text.splitlines()
    cleaned = []
    removed = 0
    for line in lines:
        if _CREDENTIAL_VAR_NAMES.search(line):
            removed += 1
            cleaned.append(f"# [REDACTED: credential line removed]")
        else:
            cleaned.append(line)

    if removed > 0:
        logger.warning("sanitiser_removed_credential_lines", count=removed, source=source_path)

    return "\n".join(cleaned)


def sanitise_yaml_dict(doc: dict, source_path: str = "") -> dict:
    """
    Strip sensitive keys from a parsed YAML document.

    For Kubernetes Secrets, removes the data: and stringData: fields.
    Returns a sanitised copy of the document.
    """
    if not isinstance(doc, dict):
        return doc

    kind = doc.get("kind", "")
    if kind == "Secret":
        sanitised = {k: v for k, v in doc.items() if k not in _SECRET_YAML_KEYS}
        if len(sanitised) < len(doc):
            logger.warning(
                "sanitiser_removed_secret_data",
                source=source_path,
                removed_keys=list(_SECRET_YAML_KEYS & set(doc.keys())),
            )
        return sanitised

    return doc
