"""
Deployment Verifier node.

Polls the Kubernetes cluster after execution to verify that the
deployment rolled out successfully. Streams status SSE events
during polling.

Treats timeout as failure and transitions to troubleshooter.
"""

import asyncio
from typing import AsyncIterator

from app.agents.state import WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger
from app.kubernetes.reader import get_deployment_status, list_events, list_pods

logger = get_logger(__name__)

POLL_INTERVAL = 5  # seconds between polls


async def deployment_verifier_node(state: WorkflowState) -> dict:
    """
    Poll deployment rollout status until success, failure, or timeout.
    Returns updated deployment_status.
    """
    settings = get_settings()
    execution_result = state.get("execution_result", {})
    cluster_ctx = state.get("cluster_context", {})
    namespace = cluster_ctx.get("namespace", "dev")
    timeout = settings.deployment_verify_timeout_seconds

    # Find the deployment name from executed resources
    deployment_name = None
    for op in execution_result.get("operations_performed", []):
        if "Deployment/" in op:
            deployment_name = op.split("Deployment/")[-1]
            break

    if not deployment_name:
        # No deployment to verify — just return success for other resource types
        return {
            "deployment_status": {
                "deployment_name": "unknown",
                "namespace": namespace,
                "desired_replicas": 0,
                "available_replicas": 0,
                "ready_replicas": 0,
                "pods": [],
                "events": [],
                "rolled_out": True,
            },
            "node_history": ["deployment_verifier"],
        }

    logger.info(
        "deployment_verifier_start",
        deployment=deployment_name,
        namespace=namespace,
        timeout=timeout,
    )

    elapsed = 0
    last_status = None

    while elapsed < timeout:
        try:
            status = await get_deployment_status(namespace, deployment_name)
            last_status = status

            if status.get("rolled_out"):
                # Success
                pods = await list_pods(namespace)
                events = await list_events(
                    namespace,
                    field_selector=f"involvedObject.name={deployment_name}"
                )

                logger.info(
                    "deployment_verifier_success",
                    deployment=deployment_name,
                    ready=status.get("ready_replicas"),
                    desired=status.get("desired_replicas"),
                )

                return {
                    "deployment_status": {
                        "deployment_name": deployment_name,
                        "namespace": namespace,
                        "desired_replicas": status.get("desired_replicas", 0),
                        "available_replicas": status.get("available_replicas", 0),
                        "ready_replicas": status.get("ready_replicas", 0),
                        "pods": pods,
                        "events": events[:10],
                        "rolled_out": True,
                    },
                    "node_history": ["deployment_verifier"],
                }

            # Check for failure conditions in pods
            pods = await list_pods(namespace)
            for pod in pods:
                reason = pod.get("reason", "")
                if reason in ("CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull",
                               "OOMKilled", "Error", "CreateContainerConfigError"):
                    logger.warning(
                        "deployment_verifier_pod_failure",
                        pod=pod.get("name"),
                        reason=reason,
                    )
                    events = await list_events(namespace)
                    return {
                        "deployment_status": {
                            "deployment_name": deployment_name,
                            "namespace": namespace,
                            "desired_replicas": status.get("desired_replicas", 0),
                            "available_replicas": status.get("available_replicas", 0),
                            "ready_replicas": status.get("ready_replicas", 0),
                            "pods": pods,
                            "events": events[:10],
                            "rolled_out": False,
                            "failure_reason": reason,
                        },
                        "node_history": ["deployment_verifier"],
                    }

        except Exception as e:
            logger.warning("deployment_verifier_poll_error", error=str(e))

        await asyncio.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL

    # Timeout
    logger.warning("deployment_verifier_timeout", deployment=deployment_name, elapsed=elapsed)

    try:
        events = await list_events(namespace)
    except Exception:
        events = []

    return {
        "deployment_status": {
            "deployment_name": deployment_name,
            "namespace": namespace,
            "desired_replicas": last_status.get("desired_replicas", 0) if last_status else 0,
            "available_replicas": last_status.get("available_replicas", 0) if last_status else 0,
            "ready_replicas": last_status.get("ready_replicas", 0) if last_status else 0,
            "pods": [],
            "events": events[:10],
            "rolled_out": False,
            "failure_reason": f"Deployment did not complete within {timeout}s",
        },
        "node_history": ["deployment_verifier"],
    }
