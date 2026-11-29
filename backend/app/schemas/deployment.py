"""Pydantic schemas for deployment and approval endpoints."""

from typing import List, Literal, Optional
from pydantic import BaseModel


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "reject"]


class ApprovalResponse(BaseModel):
    deployment_id: str
    decision: str
    status: str
    message: str


class DeploymentHistoryItem(BaseModel):
    id: str
    conversation_id: Optional[str]
    cluster_context: str
    namespace: str
    combined_manifest_hash: str
    approval_status: str
    approved_at: Optional[str]
    executed_at: Optional[str]
    deployment_status: Optional[str]
    created_at: str


class DeploymentHistoryResponse(BaseModel):
    deployments: List[DeploymentHistoryItem]
    total: int


class DeploymentDetailResponse(BaseModel):
    id: str
    conversation_id: Optional[str]
    cluster_context: str
    namespace: str
    combined_manifest_hash: str
    manifest_json: str
    approval_status: str
    approved_at: Optional[str]
    executed_at: Optional[str]
    execution_result_json: Optional[str]
    deployment_status: Optional[str]
    created_at: str
