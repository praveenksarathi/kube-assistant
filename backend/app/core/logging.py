"""
Structured logging configuration using structlog.

In development (LOG_FORMAT=console): coloured, human-readable output.
In production (LOG_FORMAT=json): newline-delimited JSON, one object per log line.

Usage in any module:
    from app.core.logging import get_logger
    logger = get_logger(__name__)
    logger.info("event_name", key="value", other_key=123)

Security note: never pass secret values, tokens, or kubeconfig credentials
to any logger call.
"""

import logging
import sys
from typing import Any

import structlog


def configure_logging(log_level: str = "INFO", log_format: str = "console") -> None:
    """
    Configure structlog and the standard library logging bridge.
    Call once at application startup.
    """
    level = getattr(logging, log_level.upper(), logging.INFO)

    # Shared processors applied to every log record
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    if log_format == "json":
        # Production: machine-readable JSON
        processors = shared_processors + [
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ]
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
    else:
        # Development: coloured console output
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True),
        ]
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Bridge standard library logging into structlog.
    # Use force=True to reconfigure if already set up (e.g. by uvicorn).
    # Pass handlers separately — do not mix with stream/filename.
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    # Remove any existing handlers uvicorn may have added
    root_logger.handlers.clear()
    root_logger.addHandler(handler)

    # Silence noisy libraries
    for noisy in ("uvicorn.access", "httpx", "httpcore", "kubernetes"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Return a structlog logger bound to the given name.

    Example:
        logger = get_logger(__name__)
        logger.info("server_started", host="127.0.0.1", port=8000)
    """
    return structlog.get_logger(name)


def bind_request_id(request_id: str) -> None:
    """Bind a request ID to the current async context for all subsequent log calls."""
    structlog.contextvars.bind_contextvars(request_id=request_id)


def clear_request_context() -> None:
    """Clear per-request context variables at the end of a request."""
    structlog.contextvars.clear_contextvars()
