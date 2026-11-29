"""
LangGraph workflow state definition.

WorkflowState is the single source of truth passed between every node.
Nodes return only the fields they modify — LangGraph merges them back.

Security notes:
- Never store kubeconfig credentials, tokens, or Secret values in state.
- manifest_json may be stored but must not contain Kubernetes Secret data values.
- node_history is for debugging only, not shown to end users.
"""

from typing import Annotated, Any, Literal, Optional
from typing_extensions import TypedDict
import operator


class RetrievedDocument(TypedDict):
    document_id: str
    source_path: str
    source_url: str
    document_name: str
    doc_type: str
    section: str
    version: str
    content: str
    rrf_score: float


class AppContext(TypedDict):
    workspace_id: Optional[str]
    workspace_path: Optional[str]
    app_type: Optional[str]           # python_fastapi, nodejs_express, java_spring_boot, etc.
    detected_port: Optional[int]
    detected_health_path: Optional[str]
    dockerfile_present: bool
    env_var_names: list[str]          # names only, never values
    assumptions: list[str]
    unknowns: list[str]


class ClusterContext(TypedDict):
    kubeconfig_path: str
    context_name: str
    cluster_name: str
    server_version: Optional[str]
    namespace: str


class WorkflowState(TypedDict):
    # Identity
    conversation_id: str
    workflow_id: str

    # Input
    user_request: str
    intent: Optional[str]
    intent_confidence: Optional[float]
    intent_entities: dict[str, Any]   # extracted entities: namespace, image, replicas, etc.

    # Context
    application_context: Optional[AppContext]
    cluster_context: Optional[ClusterContext]

    # RAG
    retrieved_documents: list[RetrievedDocument]

    # Planning
    execution_plan: Optional[dict]
    clarifications_needed: list[str]

    # Manifests (post M6)
    generated_manifests: Optional[list[dict]]
    combined_manifest_hash: Optional[str]

    # Validation (post M6)
    validation_results: Optional[dict]
    validation_retry_count: int

    # Approval (post M7)
    approval_status: Literal["none", "pending", "approved", "rejected", "expired", "consumed"]
    approval_token: Optional[str]

    # Execution (post M7)
    execution_result: Optional[dict]
    deployment_status: Optional[dict]

    # Error handling
    error_details: Optional[dict]
    node_history: Annotated[list[str], operator.add]  # append-only

    # Output
    final_response: Optional[str]
    response_type: Literal["text", "manifest", "approval_request", "deployment_summary", "error"]
    citations: list[RetrievedDocument]


def make_initial_state(
    conversation_id: str,
    workflow_id: str,
    user_request: str,
    cluster_context: Optional[ClusterContext] = None,
) -> WorkflowState:
    """Create a fresh WorkflowState for a new request."""
    return WorkflowState(
        conversation_id=conversation_id,
        workflow_id=workflow_id,
        user_request=user_request,
        intent=None,
        intent_confidence=None,
        intent_entities={},
        application_context=None,
        cluster_context=cluster_context or ClusterContext(
            kubeconfig_path="",
            context_name="",
            cluster_name="",
            server_version=None,
            namespace="dev",
        ),
        retrieved_documents=[],
        execution_plan=None,
        clarifications_needed=[],
        generated_manifests=None,
        combined_manifest_hash=None,
        validation_results=None,
        validation_retry_count=0,
        approval_status="none",
        approval_token=None,
        execution_result=None,
        deployment_status=None,
        error_details=None,
        node_history=[],
        final_response=None,
        response_type="text",
        citations=[],
    )
