"""
Context Resolver node.

Loads application workspace and cluster context from settings and
the extracted intent entities. Validates the target namespace against
the permitted list.
"""

from app.agents.state import ClusterContext, WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


async def context_resolver_node(state: WorkflowState) -> dict:
    """
    Resolve cluster context and target namespace.

    Priority for namespace:
    1. Extracted from user message (intent_entities)
    2. First permitted namespace from settings
    """
    settings = get_settings()
    entities = state.get("intent_entities", {})
    permitted = settings.permitted_namespaces

    # Resolve namespace
    requested_ns = entities.get("namespace")
    clarifications = list(state.get("clarifications_needed", []))

    if requested_ns and requested_ns not in permitted:
        clarifications.append(
            f"Namespace '{requested_ns}' is not in the permitted list: "
            f"{', '.join(permitted)}. Which namespace should I use?"
        )
        namespace = permitted[0] if permitted else "default"
    elif requested_ns:
        namespace = requested_ns
    else:
        namespace = permitted[0] if permitted else "default"

    # Build cluster context from settings
    cluster_context = ClusterContext(
        kubeconfig_path=settings.kubeconfig_path,
        context_name=settings.kubernetes_context,
        cluster_name=settings.kubernetes_context.replace("kind-", ""),
        server_version=None,  # filled in by kubernetes integration (M5)
        namespace=namespace,
    )

    logger.info(
        "context_resolved",
        namespace=namespace,
        context=settings.kubernetes_context,
        permitted=permitted,
    )

    return {
        "cluster_context": cluster_context,
        "clarifications_needed": clarifications,
        "node_history": ["context_resolver"],
    }
