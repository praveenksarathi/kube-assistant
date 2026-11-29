"""
Kubernetes cluster inspection endpoints.

All endpoints are READ-ONLY. No mutations.
Namespace parameter is validated against PERMITTED_NAMESPACES.

GET /api/v1/kubernetes/health
GET /api/v1/kubernetes/version
GET /api/v1/kubernetes/namespaces
GET /api/v1/kubernetes/pods?namespace=dev
GET /api/v1/kubernetes/pods/{name}/logs?namespace=dev&tail=100
GET /api/v1/kubernetes/deployments?namespace=dev
GET /api/v1/kubernetes/services?namespace=dev
GET /api/v1/kubernetes/events?namespace=dev
GET /api/v1/kubernetes/ingresses?namespace=dev
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Optional

from app.core.config import get_settings
from app.core.exceptions import KubernetesUnreachableError, NamespaceNotPermittedError
from app.core.logging import get_logger
from app.kubernetes.diagnostics import check_cluster_connectivity
from app.kubernetes.reader import (
    get_server_version,
    list_namespaces,
    list_pods,
    get_pod_logs,
    list_deployments,
    list_services,
    list_events,
    list_ingresses,
)
from app.schemas.kubernetes import (
    ClusterHealthResponse,
    ServerVersionResponse,
    NamespaceListResponse,
    NamespaceSummary,
    PodListResponse,
    PodSummary,
    PodLogsResponse,
    DeploymentListResponse,
    DeploymentSummary,
    ServiceListResponse,
    ServiceSummary,
    ServicePort,
    EventListResponse,
    EventSummary,
    IngressListResponse,
    IngressSummary,
    IngressRule,
)

router = APIRouter(prefix="/kubernetes", tags=["Kubernetes"])
logger = get_logger(__name__)


def _handle_k8s_error(e: Exception) -> None:
    """Convert Kubernetes exceptions to HTTP errors."""
    if isinstance(e, NamespaceNotPermittedError):
        raise HTTPException(status_code=403, detail=str(e))
    if isinstance(e, KubernetesUnreachableError):
        raise HTTPException(status_code=503, detail=str(e))
    raise HTTPException(status_code=500, detail=f"Kubernetes error: {e}")


@router.get("/health", response_model=ClusterHealthResponse)
async def cluster_health() -> ClusterHealthResponse:
    """Check Kubernetes cluster connectivity and return server version."""
    settings = get_settings()
    result = await check_cluster_connectivity()
    return ClusterHealthResponse(
        connected=result["connected"],
        version=result.get("version"),
        context=settings.kubernetes_context,
        error=result.get("error"),
    )


@router.get("/version", response_model=ServerVersionResponse)
async def server_version() -> ServerVersionResponse:
    """Return the Kubernetes server version."""
    try:
        v = await get_server_version()
        return ServerVersionResponse(**v)
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/namespaces", response_model=NamespaceListResponse)
async def get_namespaces() -> NamespaceListResponse:
    """List all namespaces."""
    try:
        ns_list = await list_namespaces()
        return NamespaceListResponse(
            namespaces=[NamespaceSummary(**ns) for ns in ns_list]
        )
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/pods", response_model=PodListResponse)
async def get_pods(namespace: str = Query(..., description="Kubernetes namespace")) -> PodListResponse:
    """List pods in a namespace."""
    try:
        pods = await list_pods(namespace)
        return PodListResponse(
            namespace=namespace,
            pods=[PodSummary(**p) for p in pods],
        )
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/pods/{pod_name}/logs", response_model=PodLogsResponse)
async def get_logs(
    pod_name: str,
    namespace: str = Query(...),
    tail: int = Query(100, ge=1, le=1000),
    container: Optional[str] = Query(None),
) -> PodLogsResponse:
    """Retrieve pod logs."""
    try:
        logs = await get_pod_logs(namespace, pod_name, container=container, tail_lines=tail)
        return PodLogsResponse(pod_name=pod_name, namespace=namespace, logs=logs)
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/deployments", response_model=DeploymentListResponse)
async def get_deployments(namespace: str = Query(...)) -> DeploymentListResponse:
    """List deployments in a namespace."""
    try:
        deployments = await list_deployments(namespace)
        return DeploymentListResponse(
            namespace=namespace,
            deployments=[DeploymentSummary(**d) for d in deployments],
        )
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/services", response_model=ServiceListResponse)
async def get_services(namespace: str = Query(...)) -> ServiceListResponse:
    """List services in a namespace."""
    try:
        services = await list_services(namespace)
        result = []
        for s in services:
            ports = [ServicePort(**p) for p in s.get("ports", [])]
            result.append(ServiceSummary(**{**s, "ports": ports}))
        return ServiceListResponse(namespace=namespace, services=result)
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/events", response_model=EventListResponse)
async def get_events(
    namespace: str = Query(...),
    field_selector: Optional[str] = Query(None),
) -> EventListResponse:
    """List recent events in a namespace."""
    try:
        events = await list_events(namespace, field_selector=field_selector)
        return EventListResponse(
            namespace=namespace,
            events=[EventSummary(**e) for e in events],
        )
    except Exception as e:
        _handle_k8s_error(e)


@router.get("/ingresses", response_model=IngressListResponse)
async def get_ingresses(namespace: str = Query(...)) -> IngressListResponse:
    """List ingresses in a namespace."""
    try:
        ingresses = await list_ingresses(namespace)
        result = []
        for ing in ingresses:
            rules = [IngressRule(**r) for r in ing.get("rules", [])]
            result.append(IngressSummary(**{**ing, "rules": rules}))
        return IngressListResponse(namespace=namespace, ingresses=result)
    except Exception as e:
        _handle_k8s_error(e)
