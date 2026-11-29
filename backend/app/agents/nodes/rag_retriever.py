"""
RAG Retriever node.

Retrieves relevant documentation from Qdrant based on the user request
and detected intent. Expands the query for deployment-related intents
to fetch more targeted context.
"""

from app.agents.state import RetrievedDocument, WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Intent-specific query expansion terms
_INTENT_EXPANSION = {
    "deployment_execution": "kubernetes deployment pod container best practices",
    "app_scaling": "kubernetes scale deployment replicas horizontal",
    "manifest_generation": "kubernetes manifest yaml deployment service best practices",
    "manifest_validation": "kubernetes manifest validation schema",
    "troubleshooting": "kubernetes troubleshooting pod failure crashloopbackoff error",
    "rollback": "kubernetes rollback deployment revision history",
    "app_analysis": "kubernetes application deployment containerisation",
    "general_question": "",
    "documentation_query": "",
    "resource_inspection": "kubernetes resource status describe",
}


def _build_query(state: WorkflowState) -> str:
    """Build an expanded retrieval query from the user request and intent."""
    base = state["user_request"]
    intent = state.get("intent", "general_question")
    expansion = _INTENT_EXPANSION.get(intent, "")

    # Also include detected app type if available
    app_ctx = state.get("application_context")
    if app_ctx and app_ctx.get("app_type"):
        expansion += f" {app_ctx['app_type']}"

    if expansion.strip():
        return f"{base} {expansion}"
    return base


async def rag_retriever_node(state: WorkflowState) -> dict:
    """
    Retrieve relevant documentation chunks from Qdrant.
    Returns updated retrieved_documents and node_history.
    """
    settings = get_settings()
    query = _build_query(state)

    # Get cluster version for version-aware filtering
    cluster_version = None
    ctx = state.get("cluster_context")
    if ctx:
        cluster_version = ctx.get("server_version")

    retrieved: list[RetrievedDocument] = []
    try:
        from app.rag.retrieval.retriever import retrieve
        docs = await retrieve(
            query=query,
            top_k=settings.rag_top_k_final,
            cluster_version=cluster_version,
        )
        retrieved = [
            RetrievedDocument(
                document_id=d.document_id,
                source_path=d.source_path,
                source_url=d.source_url,
                document_name=d.document_name,
                doc_type=d.doc_type,
                section=d.section,
                version=d.version,
                content=d.content,
                rrf_score=d.rrf_score,
            )
            for d in docs
        ]
        logger.info(
            "rag_retriever_complete",
            intent=state.get("intent"),
            query_len=len(query),
            docs_found=len(retrieved),
        )
    except Exception as e:
        logger.warning("rag_retriever_failed", error=str(e))

    return {
        "retrieved_documents": retrieved,
        "node_history": ["rag_retriever"],
    }
