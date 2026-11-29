"""
Kubernetes cluster connectivity diagnostics.
"""

from app.core.logging import get_logger
from app.kubernetes.client import get_k8s_client
from app.kubernetes.reader import get_server_version

logger = get_logger(__name__)


async def check_cluster_connectivity() -> dict:
    """
    Attempt to connect to the Kubernetes cluster and return status.
    Returns a dict with: connected (bool), version (str|None), error (str|None).
    """
    try:
        version = await get_server_version()
        logger.info("kubernetes_connected", version=version.get("git_version"))
        return {
            "connected": True,
            "version": version.get("git_version"),
            "error": None,
        }
    except Exception as e:
        logger.warning("kubernetes_unreachable", error=str(e))
        return {
            "connected": False,
            "version": None,
            "error": str(e),
        }
