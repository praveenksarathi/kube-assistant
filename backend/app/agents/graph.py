"""
LangGraph workflow graph definition.

This file contains ONLY graph structure — no business logic.
All logic lives in the individual node modules.

Milestones implemented:
  M4: intent → rag → response
  M6: app_analyser → manifest_generator → manifest_validator → response
  M7: approval_manager → kubernetes_executor → deployment_verifier → response

Routing decisions are Python code, not LLM decisions.
The LLM cannot change routing or bypass any node.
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
from app.agents.nodes.approval_manager import approval_manager_node
from app.agents.nodes.kubernetes_executor import kubernetes_executor_node
from app.agents.nodes.deployment_verifier import deployment_verifier_node
from app.agents.nodes.troubleshooter import troubleshooter_node

# ---------------------------------------------------------------------------
# Routing functions — pure Python, not LLM-controlled
# ---------------------------------------------------------------------------

def route_after_intent(state: WorkflowState) -> str:
    intent = state.get("intent", "general_question")
    if intent in {
        "deployment_execution", "deployment_planning",
        "manifest_generation", "app_scaling",
        "app_update", "rollback", "app_analysis",
        "resource_inspection", "troubleshooting",
    }:
        return "context_resolver"
    return "rag_retriever"
def route_after_context(state: WorkflowState) -> str:
    intent = state.get("intent", "general_question")
    entities = state.get("intent_entities", {})

    if intent in {"deployment_execution", "deployment_planning", "manifest_generation"}:
        # If the user provided an image name, we have enough to generate manifests
        # without analysing a local workspace — skip app_analyser
        if entities.get("image") or entities.get("app_name"):
            return "rag_retriever"
        # Only run app_analyser if there's a workspace to analyse
        app_ctx = state.get("application_context") or {}
        if app_ctx.get("workspace_path"):
            return "app_analyser"
        return "rag_retriever"

    if intent == "app_analysis":
        return "app_analyser"

    return "rag_retriever"


def route_after_app_analyser(state: WorkflowState) -> str:
    if state.get("clarifications_needed"):
        return "response_generator"
    return "rag_retriever"


def route_after_rag(state: WorkflowState) -> str:
    intent = state.get("intent", "general_question")
    if intent in {"deployment_execution", "deployment_planning", "manifest_generation"}:
        if not state.get("clarifications_needed"):
            return "manifest_generator"
    if intent == "troubleshooting":
        return "troubleshooter"
    return "response_generator"


def route_after_troubleshooter(state: WorkflowState) -> str:
    return "response_generator"


def route_after_manifest_generator(state: WorkflowState) -> str:
    if state.get("error_details"):
        return "response_generator"
    return "manifest_validator"


def route_after_manifest_validator(state: WorkflowState) -> str:
    validation = state.get("validation_results", {})
    retry_count = state.get("validation_retry_count", 0)
    max_retry = 2

    # Only retry if validation failed AND we haven't hit the limit
    if not validation.get("passed") and retry_count <= max_retry:
        return "manifest_generator"

    # Passed, or max retries exhausted
    intent = state.get("intent", "")
    if intent == "deployment_execution" and validation.get("passed"):
        return "approval_manager"
    return "response_generator"


def route_after_approval_manager(state: WorkflowState) -> str:
    # Workflow suspends here — the approval_required SSE event is sent
    # and the graph pauses until the user approves/rejects via the API.
    # For now we route to response_generator to send the approval request message.
    # The actual execution resumes in a separate workflow invocation.
    return "response_generator"


def route_after_executor(state: WorkflowState) -> str:
    if state.get("error_details"):
        return "response_generator"
    result = state.get("execution_result", {})
    if result.get("succeeded"):
        return "deployment_verifier"
    return "response_generator"


def route_after_verifier(state: WorkflowState) -> str:
    dep_status = state.get("deployment_status", {}) or {}
    if not dep_status.get("rolled_out", True):
        return "troubleshooter"
    return "response_generator"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    graph = StateGraph(WorkflowState)

    graph.add_node("intent_classifier", intent_classifier_node)
    graph.add_node("context_resolver", context_resolver_node)
    graph.add_node("app_analyser", app_analyser_node)
    graph.add_node("rag_retriever", rag_retriever_node)
    graph.add_node("manifest_generator", manifest_generator_node)
    graph.add_node("manifest_validator", manifest_validator_node)
    graph.add_node("approval_manager", approval_manager_node)
    graph.add_node("kubernetes_executor", kubernetes_executor_node)
    graph.add_node("deployment_verifier", deployment_verifier_node)
    graph.add_node("troubleshooter", troubleshooter_node)
    graph.add_node("response_generator", response_generator_node)

    graph.set_entry_point("intent_classifier")

    graph.add_conditional_edges(
        "intent_classifier", route_after_intent,
        {"context_resolver": "context_resolver", "rag_retriever": "rag_retriever"},
    )
    graph.add_conditional_edges(
        "context_resolver", route_after_context,
        {"app_analyser": "app_analyser", "rag_retriever": "rag_retriever"},
    )
    graph.add_conditional_edges(
        "app_analyser", route_after_app_analyser,
        {"rag_retriever": "rag_retriever", "response_generator": "response_generator"},
    )
    graph.add_conditional_edges(
        "rag_retriever", route_after_rag,
        {
            "manifest_generator": "manifest_generator",
            "troubleshooter": "troubleshooter",
            "response_generator": "response_generator",
        },
    )
    graph.add_conditional_edges(
        "manifest_generator", route_after_manifest_generator,
        {"manifest_validator": "manifest_validator", "response_generator": "response_generator"},
    )
    graph.add_conditional_edges(
        "manifest_validator", route_after_manifest_validator,
        {
            "manifest_generator": "manifest_generator",
            "approval_manager": "approval_manager",
            "response_generator": "response_generator",
        },
    )
    graph.add_conditional_edges(
        "approval_manager", route_after_approval_manager,
        {"response_generator": "response_generator"},
    )
    graph.add_conditional_edges(
        "kubernetes_executor", route_after_executor,
        {"deployment_verifier": "deployment_verifier", "response_generator": "response_generator"},
    )
    graph.add_conditional_edges(
        "deployment_verifier", route_after_verifier,
        {"troubleshooter": "troubleshooter", "response_generator": "response_generator"},
    )
    graph.add_conditional_edges(
        "troubleshooter", route_after_troubleshooter,
        {"response_generator": "response_generator"},
    )
    graph.add_edge("response_generator", END)

    return graph


_compiled_graph = None


def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph
