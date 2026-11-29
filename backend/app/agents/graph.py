"""
LangGraph workflow graph definition.

This file contains ONLY graph structure — no business logic.
All logic lives in the individual node modules.

Current graph covers M4 scope (intent → RAG → response).
Deployment, approval, and Kubernetes execution nodes are
added in M6 and M7.

Routing decisions are Python code, not LLM decisions.
The LLM cannot change the routing or bypass any node.
"""

from langgraph.graph import StateGraph, END

from app.agents.state import WorkflowState
from app.agents.nodes.intent_classifier import intent_classifier_node
from app.agents.nodes.context_resolver import context_resolver_node
from app.agents.nodes.rag_retriever import rag_retriever_node
from app.agents.nodes.response_generator import response_generator_node

# ---------------------------------------------------------------------------
# Routing functions — pure Python, not LLM-controlled
# ---------------------------------------------------------------------------

def route_after_intent(state: WorkflowState) -> str:
    """
    Route based on classified intent.

    Intents that need context resolution (deployment/k8s operations):
        → context_resolver

    Intents that only need RAG + response:
        → rag_retriever directly
    """
    intent = state.get("intent", "general_question")

    context_intents = {
        "deployment_execution",
        "deployment_planning",
        "manifest_generation",
        "manifest_validation",
        "app_scaling",
        "app_update",
        "rollback",
        "resource_inspection",
        "app_analysis",
        "troubleshooting",
    }

    if intent in context_intents:
        return "context_resolver"
    return "rag_retriever"


def route_after_context(state: WorkflowState) -> str:
    """After context resolution, always go to RAG retrieval."""
    return "rag_retriever"


def route_after_rag(state: WorkflowState) -> str:
    """
    After RAG retrieval, route based on intent.

    For M4: all intents go to response_generator.
    M6+ will add: deployment_planner, manifest_generator routes.
    """
    return "response_generator"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    """Build and return the compiled LangGraph workflow."""
    graph = StateGraph(WorkflowState)

    # Register nodes
    graph.add_node("intent_classifier", intent_classifier_node)
    graph.add_node("context_resolver", context_resolver_node)
    graph.add_node("rag_retriever", rag_retriever_node)
    graph.add_node("response_generator", response_generator_node)

    # Entry point
    graph.set_entry_point("intent_classifier")

    # Edges
    graph.add_conditional_edges(
        "intent_classifier",
        route_after_intent,
        {
            "context_resolver": "context_resolver",
            "rag_retriever": "rag_retriever",
        },
    )

    graph.add_conditional_edges(
        "context_resolver",
        route_after_context,
        {"rag_retriever": "rag_retriever"},
    )

    graph.add_conditional_edges(
        "rag_retriever",
        route_after_rag,
        {"response_generator": "response_generator"},
    )

    graph.add_edge("response_generator", END)

    return graph


# ---------------------------------------------------------------------------
# Compiled graph singleton
# ---------------------------------------------------------------------------

_compiled_graph = None


def get_graph():
    """Return the compiled graph singleton. Built once at first call."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph
