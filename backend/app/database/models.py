"""
SQLAlchemy ORM models for all application persistence.

Security notes:
- Kubernetes Secret values are NEVER stored in any column.
- Approval tokens are stored as opaque strings (not the manifest content).
- The audit log records operation metadata only, not sensitive payloads.
- LLM prompt content (which may contain document text) is stored in
  message metadata but secret-filtered before storage.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.engine import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class Conversation(Base):
    """A conversation session between the user and the assistant."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New conversation")
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False
    )

    # Relationships
    messages: Mapped[list["Message"]] = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan", lazy="select"
    )
    workspace: Mapped["Workspace | None"] = relationship("Workspace", back_populates="conversations")


class Message(Base):
    """
    A single message in a conversation.

    metadata_json stores non-sensitive workflow metadata: citations, intent,
    generated manifest hashes (not content), workflow step. Never store
    secret values, tokens, or kubeconfig data here.
    """

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # JSON blob: citations, intent, manifest_hashes, workflow_node — no secrets
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    # Relationships
    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")


class Workspace(Base):
    """An application workspace (local directory or Git repo) registered for analysis."""

    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    path: Mapped[str] = mapped_column(String(1024), nullable=False)
    app_type_detected: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False
    )

    # Relationships
    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation", back_populates="workspace"
    )
    deployments: Mapped[list["Deployment"]] = relationship(
        "Deployment", back_populates="workspace"
    )


class Deployment(Base):
    """
    A deployment record created when the approval workflow is initiated.

    manifest_json stores the full manifest content at the time of approval —
    this is used to detect manifest changes after approval.

    Security: manifest_json must never contain Kubernetes Secret data values.
    The manifest generator is responsible for not generating Secret data.
    """

    __tablename__ = "deployments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )

    # Target context
    cluster_context: Mapped[str] = mapped_column(String(255), nullable=False)
    namespace: Mapped[str] = mapped_column(String(255), nullable=False)

    # Manifest content and hash
    # combined_manifest_hash: SHA-256 of all manifest YAML content + cluster + namespace + operation
    combined_manifest_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array of K8s manifests

    # Approval lifecycle
    # Token stored as opaque string — not derivable from manifest content alone
    approval_token: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    approval_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending"
        # Values: pending | approved | rejected | expired | consumed
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Execution
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # JSON: list of operations performed, API responses (no secret values)
    execution_result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Final deployment status: succeeded | failed | pending | unknown
    deployment_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False
    )

    # Relationships
    workspace: Mapped["Workspace | None"] = relationship("Workspace", back_populates="deployments")


class AuditEvent(Base):
    """
    Immutable audit log. Records what happened, when, and to what resource.

    Security:
    - error_message must never contain secret values.
    - This table is append-only; records are never updated.
    """

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)

    # Event classification
    event_type: Mapped[str] = mapped_column(
        String(32), nullable=False
        # Values: approval_requested | approved | rejected | executed | failed | read
    )

    # Context
    conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    deployment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    namespace: Mapped[str] = mapped_column(String(255), nullable=False)
    cluster_context: Mapped[str] = mapped_column(String(255), nullable=False)

    # Operation detail
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_kind: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Verification
    manifest_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Result
    outcome: Mapped[str] = mapped_column(
        String(16), nullable=False
        # Values: success | failure | rejected | skipped
    )
    # Human-readable error — must not contain secret values
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )


class RagDocument(Base):
    """Tracks documents that have been ingested into the Qdrant vector database."""

    __tablename__ = "rag_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)

    # Source information
    source_path: Mapped[str] = mapped_column(String(1024), nullable=False, index=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(
        String(32), nullable=False
        # Values: markdown | pdf | html | yaml | dockerfile | text
    )
    version: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Content integrity
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # Ingestion state
    ingestion_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending"
        # Values: pending | complete | failed
    )
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    collection_name: Mapped[str] = mapped_column(String(128), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
