"""
Kubernetes write operations.

ALL write operations require a valid, consumed approval token.
This module must NEVER be called without first validating the token
through app.security.approval.validate_and_consume_token().

Uses kubernetes.utils.create_from_dict for applying manifests.
Never executes shell commands.
"""

import asyncio
from typing import Any

import yaml
from kubernetes import client, utils as k8s_utils
from kubernetes.client.exceptions import ApiException

from app.core.exceptions import KubernetesError, KubernetesUnreachableError
from app.core.logging import get_logger
from app.kubernetes.client import get_k8s_client

logger = get_logger(__name__)

API_TIMEOUT = 30


async def apply_manifest(yaml_content: str, namespace: str) -> dict:
    """
    Apply a single Kubernetes manifest (create or patch).

    Returns a result dict with resource_kind, resource_name, action (created/updated), error.
    """
    try:
        doc = yaml.safe_load(yaml_content)
        if not doc:
            return {"error": "Empty manifest"}

        kind = doc.get("kind", "Unknown")
        name = doc.get("metadata", {}).get("name", "unknown")

        # Ensure namespace is set
        if "metadata" not in doc:
            doc["metadata"] = {}
        if not doc["metadata"].get("namespace"):
            doc["metadata"]["namespace"] = namespace

        mgr = get_k8s_client()
        mgr._ensure_loaded()

        loop = asyncio.get_event_loop()

        def _apply():
            try:
                # Try create first
                k8s_utils.create_from_dict(client.ApiClient(), doc, namespace=namespace)
                return {"resource_kind": kind, "resource_name": name, "action": "created", "error": None}
            except ApiException as e:
                if e.status == 409:
                    # Already exists — patch it
                    return _patch_resource(doc, kind, name, namespace)
                raise

        result = await asyncio.wait_for(
            loop.run_in_executor(None, _apply),
            timeout=API_TIMEOUT,
        )

        logger.info(
            "kubernetes_resource_applied",
            kind=kind,
            name=name,
            namespace=namespace,
            action=result.get("action"),
        )
        return result

    except asyncio.TimeoutError:
        return {"resource_kind": kind, "resource_name": name, "error": "API call timed out", "action": "failed"}
    except Exception as e:
        logger.error("kubernetes_apply_error", error=str(e))
        return {"resource_kind": doc.get("kind", "?"), "resource_name": doc.get("metadata", {}).get("name", "?"), "error": str(e), "action": "failed"}


def _patch_resource(doc: dict, kind: str, name: str, namespace: str) -> dict:
    """Patch an existing resource using server-side apply equivalent."""
    mgr = get_k8s_client()

    try:
        if kind == "Deployment":
            mgr.apps_v1.patch_namespaced_deployment(name=name, namespace=namespace, body=doc)
        elif kind == "Service":
            mgr.core_v1.patch_namespaced_service(name=name, namespace=namespace, body=doc)
        elif kind == "ConfigMap":
            mgr.core_v1.patch_namespaced_config_map(name=name, namespace=namespace, body=doc)
        else:
            return {"resource_kind": kind, "resource_name": name, "error": f"Patch not implemented for {kind}", "action": "skipped"}
        return {"resource_kind": kind, "resource_name": name, "action": "updated", "error": None}
    except ApiException as e:
        return {"resource_kind": kind, "resource_name": name, "error": f"Patch failed: {e.reason}", "action": "failed"}


async def apply_manifests(manifests: list[dict], namespace: str) -> list[dict]:
    """
    Apply a list of manifests in order.

    Returns a list of result dicts. Never raises — errors are captured per-resource.
    """
    results = []
    for manifest in manifests:
        yaml_content = manifest.get("yaml_content", "")
        if not yaml_content:
            continue
        result = await apply_manifest(yaml_content, namespace)
        results.append(result)
    return results


async def scale_deployment(namespace: str, deployment_name: str, replicas: int) -> dict:
    """Scale a deployment to the specified number of replicas."""
    mgr = get_k8s_client()
    loop = asyncio.get_event_loop()

    def _scale():
        body = {"spec": {"replicas": replicas}}
        mgr.apps_v1.patch_namespaced_deployment_scale(
            name=deployment_name, namespace=namespace, body=body
        )
        return {"deployment": deployment_name, "replicas": replicas, "action": "scaled"}

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(None, _scale),
            timeout=API_TIMEOUT,
        )
        logger.info("deployment_scaled", deployment=deployment_name, namespace=namespace, replicas=replicas)
        return result
    except Exception as e:
        return {"deployment": deployment_name, "error": str(e), "action": "failed"}


async def restart_deployment(namespace: str, deployment_name: str) -> dict:
    """Trigger a rollout restart by patching the pod template annotation."""
    from datetime import datetime, timezone
    mgr = get_k8s_client()
    loop = asyncio.get_event_loop()

    def _restart():
        now = datetime.now(timezone.utc).isoformat()
        body = {
            "spec": {
                "template": {
                    "metadata": {
                        "annotations": {"kubectl.kubernetes.io/restartedAt": now}
                    }
                }
            }
        }
        mgr.apps_v1.patch_namespaced_deployment(
            name=deployment_name, namespace=namespace, body=body
        )
        return {"deployment": deployment_name, "action": "restarted"}

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(None, _restart),
            timeout=API_TIMEOUT,
        )
        logger.info("deployment_restarted", deployment=deployment_name, namespace=namespace)
        return result
    except Exception as e:
        return {"deployment": deployment_name, "error": str(e), "action": "failed"}
