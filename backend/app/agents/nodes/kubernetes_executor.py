"""
Kubernetes Executor node — WRITE operations only.

This node applies manifests to the cluster. It MUST only be called
after validate_and_consume_token() confirms a valid approval exists.

The token check is enforced here as a second layer of defense.
"""

from app.agents.state import WorkflowState
from app.core.logging import get_logger
from app.kubernetes.writer import apply_manifests
from app.security.audit import write_audit_event

logger = get_logger(__name__)


async def kubernetes_executor_node(state: WorkflowState, db_session=None) -> dict:
    """
    Apply approved manifests to the Kubernetes cluster.

    Precondition: approval_status must be "approved" or "consumed".
    Returns execution_result with per-resource outcomes.
    """
    approval_status = state.get("approval_status", "none")
    if approval_status not in ("approved", "consumed"):
        logger.error(
            "kubernetes_executor_called_without_approval",
            approval_status=approval_status,
        )
        return {
            "error_details": {
                "message": "Kubernetes execution blocked: no valid approval.",
                "hint": "This is a security boundary. Deployment requires explicit human approval.",
            },
            "node_history": ["kubernetes_executor"],
        }

    manifests = state.get("generated_manifests", [])
    cluster_ctx = state.get("cluster_context", {})
    namespace = cluster_ctx.get("namespace", "dev")
    cluster_context = cluster_ctx.get("context_name", "unknown")
    conversation_id = state.get("conversation_id")

    # Get deployment_id from execution_plan (set by approval_manager)
    exec_plan = state.get("execution_plan") or {}
    approval_req = exec_plan.get("approval_request", {})
    deployment_id = approval_req.get("deployment_id")

    logger.info(
        "kubernetes_executor_start",
        namespace=namespace,
        manifest_count=len(manifests),
        deployment_id=deployment_id,
    )

    # Apply all manifests
    results = await apply_manifests(manifests, namespace)

    # Count successes and failures
    succeeded = [r for r in results if not r.get("error")]
    failed = [r for r in results if r.get("error")]

    overall_success = len(failed) == 0

    # Audit each resource
    if db_session is not None:
        for result in results:
            await write_audit_event(
                db=db_session,
                event_type="executed" if not result.get("error") else "failed",
                operation=result.get("action", "apply"),
                outcome="success" if not result.get("error") else "failure",
                namespace=namespace,
                cluster_context=cluster_context,
                conversation_id=conversation_id,
                deployment_id=deployment_id,
                resource_kind=result.get("resource_kind"),
                resource_name=result.get("resource_name"),
                error_message=result.get("error"),
            )
        await db_session.commit()

    logger.info(
        "kubernetes_executor_complete",
        succeeded=len(succeeded),
        failed=len(failed),
        namespace=namespace,
    )

    execution_result = {
        "succeeded": overall_success,
        "operations_performed": [
            f"{r.get('action', 'apply')} {r.get('resource_kind')}/{r.get('resource_name')}"
            for r in succeeded
        ],
        "errors": [
            f"{r.get('resource_kind')}/{r.get('resource_name')}: {r.get('error')}"
            for r in failed
        ],
        "api_responses": results,
    }

    return {
        "execution_result": execution_result,
        "approval_status": "consumed",
        "node_history": ["kubernetes_executor"],
    }
