"""
Approval Manager node.

Generates an approval token, persists a Deployment record, and
suspends the LangGraph workflow pending human decision.

The workflow resumes when the user approves or rejects via
POST /api/v1/deployments/{id}/approve.

Security:
- Token is server-side generated — the LLM never sees or generates it
- Token is bound to the exact manifest hash + cluster + namespace
- Modifying any parameter after approval invalidates the token
"""

from app.agents.state import WorkflowState
from app.core.logging import get_logger
from app.security.approval import compute_manifest_hash, create_deployment_record

logger = get_logger(__name__)


async def approval_manager_node(state: WorkflowState, db_session=None) -> dict:
    """
    Generate approval token and prepare the approval_required SSE payload.

    Returns approval_status=pending, approval_token, and a structured
    approval_request dict that the chat endpoint sends as an SSE event.
    """
    manifests = state.get("generated_manifests", [])
    cluster_ctx = state.get("cluster_context", {})
    validation = state.get("validation_results", {})

    cluster_context = cluster_ctx.get("context_name", "unknown")
    namespace = cluster_ctx.get("namespace", "dev")
    conversation_id = state.get("conversation_id")
    operation = "apply"

    if not manifests:
        return {
            "error_details": {"message": "No manifests to approve"},
            "node_history": ["approval_manager"],
        }

    combined_hash = compute_manifest_hash(manifests, cluster_context, namespace, operation)

    # Create DB record if session provided
    deployment_id = None
    approval_token = None

    if db_session is not None:
        deployment_id, approval_token = await create_deployment_record(
            db=db_session,
            conversation_id=conversation_id,
            cluster_context=cluster_context,
            namespace=namespace,
            manifests=manifests,
            combined_hash=combined_hash,
            operation=operation,
        )
        await db_session.commit()

    # Build the approval request payload for the SSE event
    approval_request = {
        "deployment_id": deployment_id,
        "cluster_context": cluster_context,
        "namespace": namespace,
        "resources": [
            {"kind": m.get("resource_kind"), "name": m.get("resource_name")}
            for m in manifests
        ],
        "combined_hash": combined_hash,
        "validation_summary": {
            "passed": validation.get("passed", False),
            "error_count": len(validation.get("errors", [])),
            "warning_count": len(validation.get("warnings", [])),
        },
        "manifests": [
            {"kind": m.get("resource_kind"), "name": m.get("resource_name"), "yaml": m.get("yaml_content")}
            for m in manifests
        ],
    }

    logger.info(
        "approval_requested",
        deployment_id=deployment_id,
        namespace=namespace,
        resources=[r["kind"] + "/" + r["name"] for r in approval_request["resources"]],
    )

    return {
        "approval_status": "pending",
        "approval_token": approval_token,
        "execution_plan": {**( state.get("execution_plan") or {}), "approval_request": approval_request},
        "node_history": ["approval_manager"],
    }
