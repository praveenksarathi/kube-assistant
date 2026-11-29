"""
Approval token system.

Approval tokens are the security boundary between manifest generation
and Kubernetes execution. No mutation can proceed without a valid token.

Token properties:
- Server-side generated only (never LLM-generated)
- SHA-256 hash of manifest content + cluster + namespace + operation
- Cryptographically random opaque token stored in DB
- Single-use: consumed on execution
- Expires after APPROVAL_TOKEN_EXPIRY_MINUTES
- Invalidated if manifest changes after issuance

Security: the LLM has no access to token values or the generation logic.
"""

import hashlib
import json
import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ApprovalError, ApprovalTokenExpiredError, ApprovalTokenInvalidError
from app.core.logging import get_logger
from app.database.models import AuditEvent, Deployment

logger = get_logger(__name__)


def compute_manifest_hash(
    manifests: list[dict],
    cluster_context: str,
    namespace: str,
    operation: str,
) -> str:
    """
    Compute a deterministic SHA-256 hash of the deployment parameters.

    This hash is stored with the approval token. If any parameter changes
    after approval, the hash will no longer match and execution is blocked.
    """
    # Sort manifests by resource name for deterministic ordering
    sorted_content = json.dumps(
        [m.get("yaml_content", "") for m in sorted(manifests, key=lambda x: x.get("resource_name", ""))],
        sort_keys=True,
    )
    raw = f"{sorted_content}|{cluster_context}|{namespace}|{operation}"
    return hashlib.sha256(raw.encode()).hexdigest()


async def create_deployment_record(
    db: AsyncSession,
    conversation_id: Optional[str],
    cluster_context: str,
    namespace: str,
    manifests: list[dict],
    combined_hash: str,
    operation: str = "apply",
) -> tuple[str, str]:
    """
    Create a Deployment record with a pending approval token.

    Returns (deployment_id, approval_token).
    The approval_token is an opaque random string — not derivable from content.
    """
    import uuid

    deployment_id = str(uuid.uuid4())
    approval_token = secrets.token_urlsafe(32)

    deployment = Deployment(
        id=deployment_id,
        conversation_id=conversation_id,
        workspace_id=None,
        cluster_context=cluster_context,
        namespace=namespace,
        combined_manifest_hash=combined_hash,
        manifest_json=json.dumps(manifests),
        approval_token=approval_token,
        approval_status="pending",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(deployment)
    await db.flush()

    # Audit: approval requested
    db.add(AuditEvent(
        event_type="approval_requested",
        conversation_id=conversation_id,
        deployment_id=deployment_id,
        namespace=namespace,
        cluster_context=cluster_context,
        operation=operation,
        manifest_hash=combined_hash,
        outcome="pending",
        created_at=datetime.now(timezone.utc),
    ))
    await db.flush()

    logger.info(
        "approval_token_created",
        deployment_id=deployment_id,
        namespace=namespace,
        cluster_context=cluster_context,
    )

    return deployment_id, approval_token


async def validate_and_consume_token(
    db: AsyncSession,
    deployment_id: str,
    manifests: list[dict],
    cluster_context: str,
    namespace: str,
    operation: str = "apply",
) -> Deployment:
    """
    Validate the approval token and consume it atomically.

    Checks:
    1. Deployment record exists with status "approved"
    2. Token has not expired
    3. Manifest hash matches (content unchanged since approval)

    On success: sets status to "consumed" and returns the Deployment.
    On failure: raises ApprovalError subclass.
    """
    settings = get_settings()

    result = await db.execute(
        select(Deployment).where(
            Deployment.id == deployment_id,
            Deployment.approval_status == "approved",
        )
    )
    deployment = result.scalar_one_or_none()

    if not deployment:
        raise ApprovalTokenInvalidError(
            f"No approved deployment found with id '{deployment_id}'. "
            "The deployment may have been rejected or already executed."
        )

    # Check expiry
    expiry_minutes = settings.approval_token_expiry_minutes
    approved_at = deployment.approved_at
    if approved_at:
        if approved_at.tzinfo is None:
            approved_at = approved_at.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - approved_at
        if age > timedelta(minutes=expiry_minutes):
            deployment.approval_status = "expired"
            await db.flush()
            raise ApprovalTokenExpiredError(
                f"Approval token expired after {expiry_minutes} minutes. "
                "Please request a new approval."
            )

    # Recompute hash from current manifests
    current_hash = compute_manifest_hash(manifests, cluster_context, namespace, operation)

    if deployment.combined_manifest_hash != current_hash:
        deployment.approval_status = "expired"
        await db.flush()
        raise ApprovalTokenInvalidError(
            "Manifest content changed after approval. "
            "The approval is invalidated. Please review and approve the updated manifests."
        )

    # Consume the token
    deployment.approval_status = "consumed"
    deployment.executed_at = datetime.now(timezone.utc)
    await db.flush()

    logger.info(
        "approval_token_consumed",
        deployment_id=deployment_id,
        namespace=namespace,
    )

    return deployment


async def process_approval_decision(
    db: AsyncSession,
    deployment_id: str,
    decision: str,  # "approve" or "reject"
) -> Deployment:
    """
    Record a human approval or rejection decision.

    Returns the updated Deployment record.
    Raises ApprovalTokenInvalidError if the deployment is not in pending state.
    """
    result = await db.execute(
        select(Deployment).where(Deployment.id == deployment_id)
    )
    deployment = result.scalar_one_or_none()

    if not deployment:
        raise ApprovalTokenInvalidError(f"Deployment '{deployment_id}' not found")

    if deployment.approval_status != "pending":
        raise ApprovalTokenInvalidError(
            f"Deployment is not pending approval (current status: {deployment.approval_status})"
        )

    now = datetime.now(timezone.utc)

    if decision == "approve":
        deployment.approval_status = "approved"
        deployment.approved_at = now
        event_type = "approved"
        outcome = "success"
    else:
        deployment.approval_status = "rejected"
        event_type = "rejected"
        outcome = "rejected"

    deployment.updated_at = now
    await db.flush()

    # Audit
    db.add(AuditEvent(
        event_type=event_type,
        deployment_id=deployment_id,
        namespace=deployment.namespace,
        cluster_context=deployment.cluster_context,
        operation="approve_decision",
        manifest_hash=deployment.combined_manifest_hash,
        outcome=outcome,
        created_at=now,
    ))
    await db.flush()

    logger.info(
        "approval_decision_recorded",
        deployment_id=deployment_id,
        decision=decision,
        namespace=deployment.namespace,
    )

    return deployment
