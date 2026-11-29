"""
Kubernetes client manager.

Loads kubeconfig from the path configured in settings.
Provides typed API clients for core, apps, networking, and events.

Security:
- Kubeconfig path is from settings only — never from user input.
- Credentials are never logged or passed to the LLM.
- All operations go through typed Python client methods, never shell commands.
"""

from pathlib import Path
from typing import Optional

from kubernetes import client, config as k8s_config
from kubernetes.client.exceptions import ApiException

from app.core.config import get_settings
from app.core.exceptions import KubernetesUnreachableError
from app.core.logging import get_logger

logger = get_logger(__name__)


class KubernetesClientManager:
    """
    Manages Kubernetes API client instances.
    Clients are created lazily and cached.
    """

    def __init__(self, kubeconfig_path: str, context: str):
        self._kubeconfig_path = Path(kubeconfig_path)
        self._context = context
        self._loaded = False
        self._core_v1: Optional[client.CoreV1Api] = None
        self._apps_v1: Optional[client.AppsV1Api] = None
        self._networking_v1: Optional[client.NetworkingV1Api] = None
        self._version_api: Optional[client.VersionApi] = None

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        if not self._kubeconfig_path.exists():
            raise KubernetesUnreachableError(
                f"Kubeconfig not found at {self._kubeconfig_path}. "
                "Run scripts/setup-kind.ps1 to create the kind cluster."
            )
        try:
            k8s_config.load_kube_config(
                config_file=str(self._kubeconfig_path),
                context=self._context if self._context else None,
            )
            self._loaded = True
            logger.info("kubernetes_config_loaded", context=self._context)
        except Exception as e:
            raise KubernetesUnreachableError(
                f"Failed to load kubeconfig: {e}"
            ) from e

    @property
    def core_v1(self) -> client.CoreV1Api:
        self._ensure_loaded()
        if not self._core_v1:
            self._core_v1 = client.CoreV1Api()
        return self._core_v1

    @property
    def apps_v1(self) -> client.AppsV1Api:
        self._ensure_loaded()
        if not self._apps_v1:
            self._apps_v1 = client.AppsV1Api()
        return self._apps_v1

    @property
    def networking_v1(self) -> client.NetworkingV1Api:
        self._ensure_loaded()
        if not self._networking_v1:
            self._networking_v1 = client.NetworkingV1Api()
        return self._networking_v1

    @property
    def version_api(self) -> client.VersionApi:
        self._ensure_loaded()
        if not self._version_api:
            self._version_api = client.VersionApi()
        return self._version_api


_manager: Optional[KubernetesClientManager] = None


def get_k8s_client() -> KubernetesClientManager:
    """Return the singleton KubernetesClientManager."""
    global _manager
    if _manager is None:
        settings = get_settings()
        _manager = KubernetesClientManager(
            kubeconfig_path=settings.kubeconfig_path,
            context=settings.kubernetes_context,
        )
    return _manager


def reset_k8s_client() -> None:
    """Reset the singleton — useful after kubeconfig changes."""
    global _manager
    _manager = None
