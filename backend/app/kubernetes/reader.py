"""
Kubernetes read-only operations.

All methods run synchronously via asyncio executor to avoid blocking
the event loop — the kubernetes Python client is sync-only.

Returns Pydantic-compatible dicts, never raw kubernetes API objects.
Sensitive data (Secret values, tokens) is never returned.
"""

import asyncio
from datetime import datetime, timezone
from typing import Any, Optional

from kubernetes.client.exceptions import ApiException

from app.core.exceptions import KubernetesUnreachableError, NamespaceNotPermittedError
from app.core.config import get_settings
from app.core.logging import get_logger
from app.kubernetes.client import get_k8s_client

logger = get_logger(__name__)

API_TIMEOUT = 10  # seconds


def _run_sync(fn, *args, **kwargs) -> Any:
    """Run a synchronous kubernetes API call in a thread executor."""
    return fn(*args, **kwargs)


async def _async_k8s(fn, *args, **kwargs) -> Any:
    """Wrap a sync kubernetes call for async use."""
    loop = asyncio.get_event_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, lambda: fn(*args, **kwargs)),
            timeout=API_TIMEOUT,
        )
    except asyncio.TimeoutError:
        raise KubernetesUnreachableError(
            f"Kubernetes API call timed out after {API_TIMEOUT}s"
        )
    except ApiException as e:
        if e.status == 401:
            raise KubernetesUnreachableError("Kubernetes authentication failed — check kubeconfig")
        raise KubernetesUnreachableError(f"Kubernetes API error {e.status}: {e.reason}")


def _validate_namespace(namespace: str) -> None:
    """Raise NamespaceNotPermittedError if namespace is not in the permitted list."""
    settings = get_settings()
    if namespace not in settings.permitted_namespaces:
        raise NamespaceNotPermittedError(
            f"Namespace '{namespace}' is not permitted. "
            f"Allowed: {', '.join(settings.permitted_namespaces)}"
        )


def _age(timestamp) -> str:
    """Return a human-readable age string from a kubernetes timestamp."""
    if not timestamp:
        return "unknown"
    if hasattr(timestamp, 'replace'):
        # datetime object
        now = datetime.now(timezone.utc)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        delta = now - timestamp
        seconds = int(delta.total_seconds())
        if seconds < 60:
            return f"{seconds}s"
        elif seconds < 3600:
            return f"{seconds // 60}m"
        elif seconds < 86400:
            return f"{seconds // 3600}h"
        else:
            return f"{seconds // 86400}d"
    return str(timestamp)


# ---------------------------------------------------------------------------
# Cluster info
# ---------------------------------------------------------------------------

async def get_server_version() -> dict:
    """Return Kubernetes server version information."""
    mgr = get_k8s_client()
    version = await _async_k8s(mgr.version_api.get_code)
    return {
        "git_version": version.git_version,
        "major": version.major,
        "minor": version.minor,
        "platform": version.platform,
    }


# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------

async def list_namespaces() -> list[dict]:
    """List all namespaces (read-only, no namespace filter needed)."""
    mgr = get_k8s_client()
    result = await _async_k8s(mgr.core_v1.list_namespace)
    return [
        {
            "name": ns.metadata.name,
            "status": ns.status.phase if ns.status else "Unknown",
            "age": _age(ns.metadata.creation_timestamp),
        }
        for ns in result.items
    ]


# ---------------------------------------------------------------------------
# Pods
# ---------------------------------------------------------------------------

async def list_pods(namespace: str) -> list[dict]:
    """List pods in a namespace with status summary."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()
    result = await _async_k8s(mgr.core_v1.list_namespaced_pod, namespace)

    pods = []
    for pod in result.items:
        containers = pod.spec.containers or []
        statuses = pod.status.container_statuses or []

        restart_count = sum(s.restart_count for s in statuses) if statuses else 0

        # Determine ready status
        ready = all(s.ready for s in statuses) if statuses else False

        # Determine phase / reason
        phase = pod.status.phase or "Unknown"
        reason = phase

        # Check for common failure states
        if statuses:
            for cs in statuses:
                if cs.state and cs.state.waiting:
                    reason = cs.state.waiting.reason or phase
                    break
                if cs.state and cs.state.terminated:
                    reason = cs.state.terminated.reason or phase
                    break

        pods.append({
            "name": pod.metadata.name,
            "namespace": namespace,
            "phase": phase,
            "reason": reason,
            "ready": ready,
            "restart_count": restart_count,
            "node": pod.spec.node_name or "unscheduled",
            "age": _age(pod.metadata.creation_timestamp),
            "containers": [c.name for c in containers],
        })
    return pods


async def get_pod_logs(
    namespace: str,
    pod_name: str,
    container: Optional[str] = None,
    tail_lines: int = 100,
) -> str:
    """Retrieve pod logs. Returns last tail_lines lines."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()

    kwargs: dict = {
        "name": pod_name,
        "namespace": namespace,
        "tail_lines": tail_lines,
        "timestamps": True,
    }
    if container:
        kwargs["container"] = container

    try:
        logs = await _async_k8s(mgr.core_v1.read_namespaced_pod_log, **kwargs)
        return logs or "(no logs)"
    except ApiException as e:
        if e.status == 400:
            return f"(container not ready or not found: {e.reason})"
        raise


# ---------------------------------------------------------------------------
# Deployments
# ---------------------------------------------------------------------------

async def list_deployments(namespace: str) -> list[dict]:
    """List deployments with replica status."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()
    result = await _async_k8s(mgr.apps_v1.list_namespaced_deployment, namespace)

    deployments = []
    for d in result.items:
        spec_replicas = d.spec.replicas or 0
        status = d.status
        deployments.append({
            "name": d.metadata.name,
            "namespace": namespace,
            "desired_replicas": spec_replicas,
            "ready_replicas": status.ready_replicas or 0,
            "available_replicas": status.available_replicas or 0,
            "updated_replicas": status.updated_replicas or 0,
            "age": _age(d.metadata.creation_timestamp),
            "images": [c.image for c in d.spec.template.spec.containers],
        })
    return deployments


async def get_deployment_status(namespace: str, deployment_name: str) -> dict:
    """Get detailed status for a single deployment."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()
    d = await _async_k8s(
        mgr.apps_v1.read_namespaced_deployment,
        name=deployment_name,
        namespace=namespace,
    )
    status = d.status
    conditions = []
    if status.conditions:
        for c in status.conditions:
            conditions.append({
                "type": c.type,
                "status": c.status,
                "reason": c.reason,
                "message": c.message,
            })

    return {
        "name": deployment_name,
        "namespace": namespace,
        "desired_replicas": d.spec.replicas or 0,
        "ready_replicas": status.ready_replicas or 0,
        "available_replicas": status.available_replicas or 0,
        "updated_replicas": status.updated_replicas or 0,
        "conditions": conditions,
        "rolled_out": (status.ready_replicas or 0) >= (d.spec.replicas or 0),
    }


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------

async def list_services(namespace: str) -> list[dict]:
    """List services in a namespace."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()
    result = await _async_k8s(mgr.core_v1.list_namespaced_service, namespace)

    services = []
    for svc in result.items:
        ports = []
        if svc.spec.ports:
            for p in svc.spec.ports:
                ports.append({
                    "name": p.name or "",
                    "port": p.port,
                    "target_port": str(p.target_port) if p.target_port else "",
                    "protocol": p.protocol or "TCP",
                })
        services.append({
            "name": svc.metadata.name,
            "namespace": namespace,
            "type": svc.spec.type or "ClusterIP",
            "cluster_ip": svc.spec.cluster_ip or "",
            "ports": ports,
            "age": _age(svc.metadata.creation_timestamp),
        })
    return services


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

async def list_events(namespace: str, field_selector: Optional[str] = None) -> list[dict]:
    """List recent events in a namespace."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()

    kwargs: dict = {"namespace": namespace}
    if field_selector:
        kwargs["field_selector"] = field_selector

    result = await _async_k8s(mgr.core_v1.list_namespaced_event, **kwargs)

    events = []
    for e in sorted(result.items, key=lambda x: x.last_timestamp or x.event_time or datetime.min.replace(tzinfo=timezone.utc), reverse=True)[:50]:
        events.append({
            "name": e.metadata.name,
            "namespace": namespace,
            "type": e.type or "Normal",
            "reason": e.reason or "",
            "message": e.message or "",
            "object": f"{e.involved_object.kind}/{e.involved_object.name}" if e.involved_object else "",
            "count": e.count or 1,
            "age": _age(e.last_timestamp or e.event_time),
        })
    return events


# ---------------------------------------------------------------------------
# Ingresses
# ---------------------------------------------------------------------------

async def list_ingresses(namespace: str) -> list[dict]:
    """List ingresses in a namespace."""
    _validate_namespace(namespace)
    mgr = get_k8s_client()

    try:
        result = await _async_k8s(mgr.networking_v1.list_namespaced_ingress, namespace)
        ingresses = []
        for ing in result.items:
            rules = []
            if ing.spec.rules:
                for rule in ing.spec.rules:
                    paths = []
                    if rule.http and rule.http.paths:
                        for path in rule.http.paths:
                            paths.append(path.path or "/")
                    rules.append({"host": rule.host or "*", "paths": paths})
            ingresses.append({
                "name": ing.metadata.name,
                "namespace": namespace,
                "rules": rules,
                "age": _age(ing.metadata.creation_timestamp),
            })
        return ingresses
    except ApiException as e:
        if e.status == 404:
            return []
        raise
