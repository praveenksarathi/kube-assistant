"""
LangGraph workflow graph definition.

This file contains ONLY graph structure — no business logic.
All logic lives in the individual node modules.

Milestones implemented:
  M4: intent → rag → response (general questions, troubleshooting)
  M6: app_analyser → manifest_generator → manifest_validator → response
  M7: approval_manager → kubernetes_executor → deployment_verifier (added in M7)

Routing decisions are Python code, not LLM decisions.
"""

from langgraph.graph import StateGraph, END

from app.agents.state import WorkflowState
from app.agents.nodes.intent_classifier import intent_classifier_node
from app.agents.nodes.context_resolver import context_resolver_node
from app.agents.nodes.rag_retriever import rag_retriever_node
from app.agents.nodes.response_generator import response_generator_node
from app.agents.nodes.app_analyser import app_analyser_node
from app.agents.nodes.manifest_generator import manifest_generator_node
from app.agents.nodes.manifest_validator import manifest_validator_node

# ---------------------------------------------------------------------------
# Routing functions
# ---------------------------------------------------------------------------

def route_after_intent(state: WorkflowState) -> str:
    intent = state.get("intent", "general_question")
    if intent in {
        "deployment_execution", "deployment_planning",
        "manifest_generation", "app_scaling",
        "app_update", "rollback", "app_analysis",
    }:
        return "context_resolver"
    if intent in {"resource_inspection", "troubleshooting"}:
        return "context_resolver"
    return "rag_retriever"


def route_after_context(state: WorkflowState) -> str:
    intent = state.get("intent", "general_question")
    if intent in {
        "deployment_execution", "deployment_planning",
        "manifest_generation", "app_analysis",
    }:
        return "app_analyser"
    return "rag_retriever"


def route_after_app_analyser(state: WorkflowState) -> str:
    # If clarifications are needed, go straight to response
    if state.get("clarifications_needed"):
        return "response_generator"
    return "rag_retriever"


def route_after_rag(state: WorkflowState) -> str:
    intent = state.get("intent", "general_question")
    if intent in {
        "deployment_execution", "deployment_planning", "manifest_generation",
    }:
        # Only generate manifests if app context is populated
        app_ctx = state.get("application_context")
        if app_ctx and not state.get("clarifications_needed"):
            return "manifest_generator"
    return "response_generator"


def route_after_manifest_generator(state: WorkflowState) -> str:
    if state.get("error_details"):
        return "response_generator"
    return "manifest_validator"


def route_after_manifest_validator(state: WorkflowState) -> str:
    validation = state.get("validation_results", {})
    retry_count = state.get("validation_retry_count", 0)
    settings_max = 2  # max_manifest_retry

    if not validation.get("passed") and retry_count < settings_max:
        # Retry manifest generation
        return "manifest_generator"

    # Validation passed (or max retries reached) → response
    # M7 will add: approval_manager here for deployment_execution intent
    return "response_generator"


def route_after_rag_for_troubleshoot(state: WorkflowState) -> str:
    return "response_generator"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    graph = StateGraph(WorkflowState)

    # Register all nodes
    graph.add_node("intent_classifier", intent_classifier_node)
    graph.add_node("context_resolver", context_resolver_node)
    graph.add_node("app_analyser", app_analyser_node)
    graph.add_node("rag_retriever", rag_retriever_node)
    graph.add_node("manifest_generator", manifest_generator_node)
    graph.add_node("manifest_validator", manifest_validator_node)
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
        {
            "app_analyser": "app_analyser",
            "rag_retriever": "rag_retriever",
        },
    )

    graph.add_conditional_edges(
        "app_analyser",
        route_after_app_analyser,
        {
            "rag_retriever": "rag_retriever",
            "response_generator": "response_generator",
        },
    )

    graph.add_conditional_edges(
        "rag_retriever",
        route_after_rag,
        {
            "manifest_generator": "manifest_generator",
            "response_generator": "response_generator",
        },
    )

    graph.add_conditional_edges(
        "manifest_generator",
        route_after_manifest_generator,
        {
            "manifest_validator": "manifest_validator",
            "response_generator": "response_generator",
        },
    )

    graph.add_conditional_edges(
        "manifest_validator",
        route_after_manifest_validator,
        {
            "manifest_generator": "manifest_generator",
            "response_generator": "response_generator",
        },
    )

    graph.add_edge("response_generator", END)

    return graph


# ---------------------------------------------------------------------------
# Compiled graph singleton
# ---------------------------------------------------------------------------

_compiled_graph = None


def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph
