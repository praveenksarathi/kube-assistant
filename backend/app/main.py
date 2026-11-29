"""
Kube Assistant — FastAPI application entry point.

Application lifecycle:
1. Load and validate settings.
2. Configure structured logging.
3. Run database migrations.
4. Start API server.

The application binds to 127.0.0.1 by default and must not be exposed
to external network interfaces in development.
"""

import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.exceptions import KubeAssistantError
from app.core.logging import bind_request_id, clear_request_context, configure_logging, get_logger

logger = get_logger(__name__)


async def _run_migrations() -> None:
    """Run Alembic migrations to bring the database schema up to date."""
    import asyncio
    from alembic.config import Config
    from alembic import command
    import os

    # Alembic must be run synchronously; wrap in a thread
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _run_alembic_sync)


def _run_alembic_sync() -> None:
    """Synchronous Alembic migration runner."""
    import os
    from alembic.config import Config
    from alembic import command

    # Find alembic.ini relative to this file's package root
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alembic_ini = os.path.join(backend_dir, "alembic.ini")

    if not os.path.exists(alembic_ini):
        logger.warning("alembic_ini_not_found", path=alembic_ini)
        return

    alembic_cfg = Config(alembic_ini)
    command.upgrade(alembic_cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown tasks."""
    settings = get_settings()

    # 1. Configure logging (must be first)
    configure_logging(log_level=settings.log_level, log_format=settings.log_format)

    logger.info(
        "application_starting",
        version="0.1.0",
        environment=settings.environment,
        host=settings.api_host,
        port=settings.api_port,
        llm_model=settings.llm_model,
        embed_model=settings.embed_model,
    )

    # 2. Initialise database engine
    from app.database.engine import create_engine_and_session
    create_engine_and_session()

    # 3. Run migrations
    try:
        await _run_migrations()
        logger.info("database_migrations_complete")
    except Exception as e:
        logger.error("database_migrations_failed", error=str(e))

    # 4. Initialise Qdrant collection
    try:
        from app.rag.qdrant_client import ensure_collection_exists
        await ensure_collection_exists()
        logger.info("qdrant_collection_ready")
    except Exception as e:
        logger.warning("qdrant_collection_init_failed", error=str(e))
        # Non-fatal — RAG features will be unavailable but chat still works

    logger.info("application_started")

    yield  # Application runs here

    logger.info("application_shutting_down")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Kube Assistant",
        description=(
            "A fully local, AI-powered agentic Kubernetes deployment assistant. "
            "Uses Ollama for local LLM inference, Qdrant for RAG, and the official "
            "Kubernetes Python client for cluster operations."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS — allow only the local frontend
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-Request-ID"],
    )

    # Request ID middleware
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        bind_request_id(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            clear_request_context()

    # Global exception handler for application errors
    @app.exception_handler(KubeAssistantError)
    async def kube_assistant_error_handler(request: Request, exc: KubeAssistantError):
        logger.warning(
            "application_error",
            error_type=type(exc).__name__,
            error=str(exc),
            path=request.url.path,
        )
        return JSONResponse(
            status_code=400,
            content={
                "error_code": type(exc).__name__.upper(),
                "message": str(exc),
            },
        )

    # Mount routers
    from app.api.routes.health import router as health_router
    from app.api.routes.system import router as system_router
    from app.api.routes.models import router as models_router
    from app.api.routes.chat import router as chat_router
    from app.api.routes.rag import router as rag_router
    from app.api.routes.kubernetes import router as kubernetes_router
    from app.api.routes.manifests import router as manifests_router
    from app.api.routes.deployments import router as deployments_router

    app.include_router(health_router, prefix="/api")
    app.include_router(system_router, prefix="/api/v1")
    app.include_router(models_router, prefix="/api/v1")
    app.include_router(chat_router, prefix="/api/v1")
    app.include_router(rag_router, prefix="/api/v1")
    app.include_router(kubernetes_router, prefix="/api/v1")
    app.include_router(manifests_router, prefix="/api/v1")
    app.include_router(deployments_router, prefix="/api/v1")

    return app


# Application instance used by uvicorn
app = create_app()
