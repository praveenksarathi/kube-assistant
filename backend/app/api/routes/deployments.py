"""
Deployment history and approval endpoints.

POST /api/v1/deployments/{id}/approve  — approve or reject a pending deployment
GET  /api/v1/deployments/history       — list deployment history
GET  /api/v1/deployments/{id}          — get deployment detail
"""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.dependencies import DbSession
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
from app.core.exceptions import ApprovalError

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

    - decision: "approve" or "reject"

    On approval, the LangGraph workflow resumes and applies the manifests.
    On rejection, no changes are made to the cluster.

    Security: approval is bound to the exact manifest hash stored when
    the approval was requested. If manifests changed, execution is blocked.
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

    if request.decision == "approve":
        message = "Deployment approved. The workflow will now apply the manifests."
    else:
        message = "Deployment rejected. No changes were made to the cluster."

    logger.info(
        "approval_decision",
        deployment_id=deployment_id,
        decision=request.decision,
        namespace=deployment.namespace,
    )

    return ApprovalResponse(
        deployment_id=deployment_id,
        decision=request.decision,
        status=deployment.approval_status,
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
