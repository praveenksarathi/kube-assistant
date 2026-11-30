"""
Deployment history and approval endpoints.

POST /api/v1/deployments/{id}/approve  — approve or reject; executes immediately on approval
GET  /api/v1/deployments/history       — list deployment history
GET  /api/v1/deployments/{id}          — get deployment detail
GET  /api/v1/deployments/{id}/status   — poll deployment rollout status
"""

import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.dependencies import DbSession
from app.core.exceptions import ApprovalError
from app.core.logging import get_logger
from app.database.models import Deployment
from app.schemas.deployment import (
    ApprovalRequest,
    ApprovalResponse,
    DeploymentDetailResponse,
    DeploymentHistoryItem,
    DeploymentHistoryResponse,
)
from app.security.approval import process_approval_decision

router = APIRouter(prefix="/deployments", tags=["Deployments"])
logger = get_logger(__name__)


@router.post("/{deployment_id}/approve", response_model=ApprovalResponse)
async def approve_deployment(
    deployment_id: str,
    request: ApprovalRequest,
    db: DbSession,
) -> ApprovalResponse:
    """
    Approve or reject a pending deployment.

    On approval: immediately applies the manifests to the cluster,
    records the result, and returns execution status.

    On rejection: no cluster changes are made.

    Security: the manifest hash is verified before execution.
    If the manifests changed after approval was requested, execution is blocked.
    """
    try:
        deployment = await process_approval_decision(
            db=db,
            deployment_id=deployment_id,
            decision=request.decision,
        )
        await db.commit()
    except ApprovalError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if request.decision == "reject":
        logger.info("deployment_rejected", deployment_id=deployment_id)
        return ApprovalResponse(
            deployment_id=deployment_id,
            decision="reject",
            status="rejected",
            message="Deployment rejected. No changes were made to the cluster.",
        )

    # --- EXECUTE on approval ---
    logger.info(
        "deployment_executing",
        deployment_id=deployment_id,
        namespace=deployment.namespace,
    )

    try:
        manifests = json.loads(deployment.manifest_json)
    except (json.JSONDecodeError, TypeError) as e:
        raise HTTPException(status_code=500, detail=f"Could not parse stored manifests: {e}")

    # Apply manifests to the cluster
    execution_result = {"succeeded": False, "operations_performed": [], "errors": []}
    deployment_status = "failed"

    try:
        from app.kubernetes.writer import apply_manifests
        results = await apply_manifests(manifests, deployment.namespace)

        failed = [r for r in results if r.get("error")]
        succeeded = [r for r in results if not r.get("error")]

        execution_result = {
            "succeeded": len(failed) == 0,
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
        deployment_status = "succeeded" if execution_result["succeeded"] else "failed"

    except Exception as e:
        logger.error("deployment_execution_error", deployment_id=deployment_id, error=str(e))
        execution_result["errors"].append(str(e))

    # Persist execution result
    deployment.execution_result_json = json.dumps(execution_result)
    deployment.deployment_status = deployment_status
    deployment.executed_at = datetime.now(timezone.utc)
    deployment.approval_status = "consumed"
    deployment.updated_at = datetime.now(timezone.utc)
    await db.commit()

    # Verify rollout if execution succeeded
    rollout_info = {}
    if execution_result["succeeded"]:
        try:
            from app.kubernetes.reader import get_deployment_status
            # Find the deployment name from operations
            dep_name = None
            for op in execution_result["operations_performed"]:
                if "Deployment/" in op:
                    dep_name = op.split("Deployment/")[-1]
                    break
            if dep_name:
                rollout_info = await get_deployment_status(deployment.namespace, dep_name)
        except Exception as e:
            logger.warning("rollout_check_failed", error=str(e))

    if execution_result["succeeded"]:
        message = (
            f"Deployment executed successfully. "
            f"{len(execution_result['operations_performed'])} resource(s) applied to namespace '{deployment.namespace}'."
        )
        if rollout_info:
            ready = rollout_info.get("ready_replicas", 0)
            desired = rollout_info.get("desired_replicas", 0)
            message += f" Replicas: {ready}/{desired} ready."
    else:
        message = f"Deployment failed: {'; '.join(execution_result['errors'])}"

    logger.info(
        "deployment_complete",
        deployment_id=deployment_id,
        succeeded=execution_result["succeeded"],
        namespace=deployment.namespace,
    )

    return ApprovalResponse(
        deployment_id=deployment_id,
        decision="approve",
        status=deployment_status,
        message=message,
    )


@router.get("/history", response_model=DeploymentHistoryResponse)
async def deployment_history(db: DbSession) -> DeploymentHistoryResponse:
    """List all deployments ordered by most recently created."""
    result = await db.execute(
        select(Deployment).order_by(Deployment.created_at.desc()).limit(100)
    )
    deployments = list(result.scalars().all())

    return DeploymentHistoryResponse(
        deployments=[
            DeploymentHistoryItem(
                id=d.id,
                conversation_id=d.conversation_id,
                cluster_context=d.cluster_context,
                namespace=d.namespace,
                combined_manifest_hash=d.combined_manifest_hash,
                approval_status=d.approval_status,
                approved_at=d.approved_at.isoformat() if d.approved_at else None,
                executed_at=d.executed_at.isoformat() if d.executed_at else None,
                deployment_status=d.deployment_status,
                created_at=d.created_at.isoformat(),
            )
            for d in deployments
        ],
        total=len(deployments),
    )


@router.get("/{deployment_id}", response_model=DeploymentDetailResponse)
async def get_deployment(deployment_id: str, db: DbSession) -> DeploymentDetailResponse:
    """Get full detail of a deployment including manifests and execution result."""
    result = await db.execute(
        select(Deployment).where(Deployment.id == deployment_id)
    )
    d = result.scalar_one_or_none()
    if not d:
        raise HTTPException(status_code=404, detail="Deployment not found")

    return DeploymentDetailResponse(
        id=d.id,
        conversation_id=d.conversation_id,
        cluster_context=d.cluster_context,
        namespace=d.namespace,
        combined_manifest_hash=d.combined_manifest_hash,
        manifest_json=d.manifest_json,
        approval_status=d.approval_status,
        approved_at=d.approved_at.isoformat() if d.approved_at else None,
        executed_at=d.executed_at.isoformat() if d.executed_at else None,
        execution_result_json=d.execution_result_json,
        deployment_status=d.deployment_status,
        created_at=d.created_at.isoformat(),
    )
