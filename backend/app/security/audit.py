"""
Audit log writer.

Records all significant security events. The audit log is append-only
and never contains secret values, tokens, or kubeconfig credentials.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.database.models import AuditEvent

logger = get_logger(__name__)


async def write_audit_event(
    db: AsyncSession,
    event_type: str,
    operation: str,
    outcome: str,
    namespace: str,
    cluster_context: str,
    conversation_id: Optional[str] = None,
    deployment_id: Optional[str] = None,
    resource_kind: Optional[str] = None,
    resource_name: Optional[str] = None,
    manifest_hash: Optional[str] = None,
    error_message: Optional[str] = None,
) -> None:
    """
    Write a single audit event. Never includes secrets or credentials.
    """
    event = AuditEvent(
        event_type=event_type,
        conversation_id=conversation_id,
        deployment_id=deployment_id,
        namespace=namespace,
        cluster_context=cluster_context,
        operation=operation,
        resource_kind=resource_kind,
        resource_name=resource_name,
        manifest_hash=manifest_hash,
        outcome=outcome,
        error_message=error_message,
        created_at=datetime.now(timezone.utc),
    )
    db.add(event)
    await db.flush()

    logger.info(
        "audit_event",
        event_type=event_type,
        operation=operation,
        outcome=outcome,
        namespace=namespace,
        resource=f"{resource_kind}/{resource_name}" if resource_kind else None,
    )
