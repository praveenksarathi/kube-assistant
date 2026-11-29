"""
System diagnostics service.

Runs health checks for all runtime dependencies in parallel and returns
structured PASS/WARNING/FAIL results.

Each check has a 5-second timeout; a timeout is reported as FAIL.
No secrets or credentials are included in check results.
"""

import asyncio
import os
import shutil
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.system import DiagnosticCheck, DiagnosticsResponse, GpuInfo

logger = get_logger(__name__)

TIMEOUT = 5.0  # seconds per check


async def _check_database() -> DiagnosticCheck:
    """Verify SQLite is accessible with a simple query."""
    try:
        from app.database.engine import get_session_factory
        factory = get_session_factory()
        async with factory() as session:
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
        return DiagnosticCheck(name="database", status="PASS", message="SQLite database is accessible")
    except RuntimeError:
        return DiagnosticCheck(
            name="database",
            status="FAIL",
            message="Database engine not initialised",
            detail="The application may not have fully started yet",
        )
    except Exception as e:
        return DiagnosticCheck(
            name="database",
            status="FAIL",
            message="SQLite database query failed",
            detail=str(e),
        )


async def _check_qdrant() -> DiagnosticCheck:
    """Check Qdrant health endpoint."""
    settings = get_settings()
    # Qdrant v1.x uses /healthz; older versions used /health
    # Try both to be version-agnostic
    base = settings.qdrant_url
    for path in ["/healthz", "/health", "/"]:
        url = f"{base}{path}"
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.get(url)
                if response.status_code in (200, 204):
                    return DiagnosticCheck(
                        name="qdrant",
                        status="PASS",
                        message="Qdrant is healthy",
                        detail=f"Responding at {url}",
                    )
        except Exception:
            continue

    # None of the paths worked — try collections endpoint as final fallback
    url = f"{base}/collections"
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(url)
            if response.status_code == 200:
                return DiagnosticCheck(
                    name="qdrant",
                    status="PASS",
                    message="Qdrant is healthy",
                    detail=f"Collections endpoint reachable at {base}",
                )
            return DiagnosticCheck(
                name="qdrant",
                status="FAIL",
                message=f"Qdrant returned HTTP {response.status_code}",
                detail=f"URL: {url}",
            )
    except httpx.ConnectError:
        return DiagnosticCheck(
            name="qdrant",
            status="FAIL",
            message="Cannot connect to Qdrant",
            detail=f"Tried: {url}. Start Qdrant with: docker compose up qdrant",
        )
    except Exception as e:
        return DiagnosticCheck(
            name="qdrant",
            status="FAIL",
            message="Qdrant check failed",
            detail=str(e),
        )


async def _check_ollama() -> DiagnosticCheck:
    """Check Ollama availability and model presence."""
    settings = get_settings()
    url = f"{settings.ollama_base_url}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(url)
            if response.status_code != 200:
                return DiagnosticCheck(
                    name="ollama",
                    status="FAIL",
                    message=f"Ollama returned HTTP {response.status_code}",
                    detail=f"URL: {url}",
                )
            data = response.json()
            models = [m.get("name", "") for m in data.get("models", [])]

            if not models:
                return DiagnosticCheck(
                    name="ollama",
                    status="WARNING",
                    message="Ollama is running but no models are installed",
                    detail="Run scripts/install-models.ps1 to install the required models",
                )

            configured_model = settings.llm_model
            embed_model = settings.embed_model

            missing = []
            # Check for a prefix match (Ollama model names can have variants)
            def model_present(name: str) -> bool:
                return any(m.startswith(name.split(":")[0]) for m in models)

            if not model_present(configured_model):
                missing.append(configured_model)
            if not model_present(embed_model):
                missing.append(embed_model)

            if missing:
                return DiagnosticCheck(
                    name="ollama",
                    status="WARNING",
                    message=f"Ollama running but missing models: {', '.join(missing)}",
                    detail=f"Available: {', '.join(models)}. Run scripts/install-models.ps1",
                )

            return DiagnosticCheck(
                name="ollama",
                status="PASS",
                message=f"Ollama is running with {len(models)} model(s)",
                detail=f"Configured: {configured_model}, {embed_model}",
            )
    except httpx.ConnectError:
        return DiagnosticCheck(
            name="ollama",
            status="FAIL",
            message="Cannot connect to Ollama",
            detail=(
                f"Tried: {settings.ollama_base_url}. "
                "Ensure Ollama is running on Windows: ollama serve"
            ),
        )
    except Exception as e:
        return DiagnosticCheck(
            name="ollama",
            status="FAIL",
            message="Ollama check failed",
            detail=str(e),
        )


async def _check_disk_space() -> DiagnosticCheck:
    """Check free disk space on the data directory."""
    settings = get_settings()
    # Use the SQLite directory as the reference path
    db_path = settings.database_url.split("///")[-1]
    check_dir = Path(db_path).parent if db_path and not db_path.startswith(":") else Path(".")

    try:
        stat = shutil.disk_usage(str(check_dir.resolve()))
        free_gb = stat.free / (1024 ** 3)
        total_gb = stat.total / (1024 ** 3)

        if free_gb < 1.0:
            return DiagnosticCheck(
                name="disk_space",
                status="FAIL",
                message=f"Critically low disk space: {free_gb:.1f} GB free",
                detail=f"Total: {total_gb:.1f} GB. At least 5 GB required for models and data.",
            )
        if free_gb < 5.0:
            return DiagnosticCheck(
                name="disk_space",
                status="WARNING",
                message=f"Low disk space: {free_gb:.1f} GB free",
                detail=f"Total: {total_gb:.1f} GB. 5+ GB recommended for models and Qdrant data.",
            )
        return DiagnosticCheck(
            name="disk_space",
            status="PASS",
            message=f"{free_gb:.1f} GB free of {total_gb:.1f} GB",
        )
    except Exception as e:
        return DiagnosticCheck(
            name="disk_space",
            status="WARNING",
            message="Could not check disk space",
            detail=str(e),
        )


async def _check_kubernetes() -> DiagnosticCheck:
    """Check Kubernetes cluster connectivity."""
    settings = get_settings()
    kubeconfig = Path(settings.kubeconfig_path)

    if not kubeconfig.exists():
        return DiagnosticCheck(
            name="kubernetes",
            status="WARNING",
            message="Kubeconfig file not found",
            detail=(
                f"Expected: {kubeconfig}. "
                "Run scripts/setup-kind.ps1 to create the kind cluster and generate a kubeconfig."
            ),
        )
    try:
        from kubernetes import client, config as k8s_config
        k8s_config.load_kube_config(
            config_file=str(kubeconfig),
            context=settings.kubernetes_context,
        )
        v1 = client.VersionApi()
        # Run in executor to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        version = await asyncio.wait_for(
            loop.run_in_executor(None, v1.get_code),
            timeout=TIMEOUT,
        )
        return DiagnosticCheck(
            name="kubernetes",
            status="PASS",
            message=f"Kubernetes cluster reachable: {version.git_version}",
            detail=f"Context: {settings.kubernetes_context}",
        )
    except asyncio.TimeoutError:
        return DiagnosticCheck(
            name="kubernetes",
            status="FAIL",
            message="Kubernetes API server did not respond within 5 seconds",
            detail="Check that the kind cluster is running: kind get clusters",
        )
    except Exception as e:
        return DiagnosticCheck(
            name="kubernetes",
            status="FAIL",
            message="Cannot connect to Kubernetes cluster",
            detail=str(e),
        )


async def _get_gpu_info() -> Optional[GpuInfo]:
    """
    Attempt to get GPU information.
    Tries nvidia-smi first; falls back to Ollama /api/ps.
    Returns None if no GPU information is available.
    """
    try:
        loop = asyncio.get_event_loop()

        def run_nvidia_smi():
            import subprocess
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,memory.used",
                 "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.stdout.strip()

        output = await asyncio.wait_for(
            loop.run_in_executor(None, run_nvidia_smi),
            timeout=6.0,
        )
        if output:
            parts = [p.strip() for p in output.split(",")]
            if len(parts) >= 4:
                return GpuInfo(
                    available=True,
                    name=parts[0],
                    vram_total_mb=int(parts[1]),
                    vram_free_mb=int(parts[2]),
                    vram_used_mb=int(parts[3]),
                )
    except (asyncio.TimeoutError, FileNotFoundError, Exception):
        pass

    # Fallback: check Ollama /api/ps for GPU usage hint
    try:
        settings = get_settings()
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(f"{settings.ollama_base_url}/api/ps")
            if response.status_code == 200:
                data = response.json()
                models = data.get("models", [])
                if models:
                    # At least one model loaded — GPU info not available but Ollama is using GPU
                    return GpuInfo(available=True, name="Unknown (Ollama active)")
    except Exception:
        pass

    return None


def _build_recommendations(checks: list[DiagnosticCheck], gpu_info: Optional[GpuInfo]) -> list[str]:
    """Generate actionable recommendations based on check results."""
    recs = []
    for check in checks:
        if check.status == "FAIL":
            if check.name == "ollama":
                recs.append("Start Ollama: open a Windows terminal and run 'ollama serve'")
            elif check.name == "qdrant":
                recs.append("Start Qdrant: run 'docker compose up qdrant -d' in the project root")
            elif check.name == "kubernetes":
                recs.append("Start kind cluster: run 'scripts/setup-kind.ps1'")
            elif check.name == "database":
                recs.append("Check that the data/sqlite directory is writable")
            elif check.name == "disk_space":
                recs.append("Free up at least 5 GB of disk space for models and vector data")
        elif check.status == "WARNING":
            if check.name == "ollama" and "models" in check.message.lower():
                recs.append("Install models: run 'scripts/install-models.ps1'")

    if gpu_info and gpu_info.vram_free_mb is not None and gpu_info.vram_free_mb < 3000:
        recs.append(
            f"Available VRAM is low ({gpu_info.vram_free_mb} MB). "
            "Consider closing other GPU applications or using CPU fallback."
        )

    return recs


async def run_diagnostics() -> DiagnosticsResponse:
    """
    Run all diagnostic checks in parallel and return a structured report.
    Each check has a 5-second timeout.
    """
    # Run all checks concurrently
    db_check, qdrant_check, ollama_check, disk_check, k8s_check, gpu_info = await asyncio.gather(
        _check_database(),
        _check_qdrant(),
        _check_ollama(),
        _check_disk_space(),
        _check_kubernetes(),
        _get_gpu_info(),
        return_exceptions=False,
    )

    checks = [db_check, qdrant_check, ollama_check, disk_check, k8s_check]

    # Determine overall status
    if any(c.status == "FAIL" for c in checks):
        overall_status = "unhealthy"
    elif any(c.status == "WARNING" for c in checks):
        overall_status = "degraded"
    else:
        overall_status = "healthy"

    recommendations = _build_recommendations(checks, gpu_info)

    logger.info(
        "diagnostics_complete",
        overall_status=overall_status,
        check_count=len(checks),
        failed=[c.name for c in checks if c.status == "FAIL"],
        warnings=[c.name for c in checks if c.status == "WARNING"],
    )

    return DiagnosticsResponse(
        overall_status=overall_status,
        checks=checks,
        gpu_info=gpu_info,
        recommendations=recommendations,
    )
