"""
Response Generator node.

Builds the final LLM prompt from workflow state and streams the response.
Handles general questions, resource inspection results, error states,
and clarification requests.

This node does NOT handle deployment planning or manifest generation
(those are M6 nodes). For now it handles:
- general_question / documentation_query → RAG-grounded answer
- resource_inspection → format cluster data as natural language
- troubleshooting → analyse logs/events with RAG context
- clarification needed → ask the user for missing info
- error → user-friendly error message
"""

from typing import AsyncIterator

from app.agents.state import WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.client import get_ollama_client
from app.llm.prompts import build_chat_messages, format_retrieved_documents

logger = get_logger(__name__)


async def response_generator_node(state: WorkflowState) -> dict:
    """
    Generate the final response string from workflow state.
    Returns updated final_response, response_type, citations.

    Note: actual streaming is handled by the chat endpoint which
    iterates the graph and forwards tokens. This node sets the
    response in state for non-streaming paths and for state persistence.
    """
    settings = get_settings()
    client = get_ollama_client()

    # Handle clarification needed
    if state.get("clarifications_needed"):
        questions = state["clarifications_needed"]
        response = "I need a few more details before I can help:\n\n"
        response += "\n".join(f"- {q}" for q in questions)
        return {
            "final_response": response,
            "response_type": "text",
            "citations": [],
            "node_history": ["response_generator"],
        }

    # Handle error state
    if state.get("error_details"):
        err = state["error_details"]
        response = f"I encountered an error: {err.get('message', 'Unknown error')}"
        hint = err.get("hint")
        if hint:
            response += f"\n\n{hint}"
        return {
            "final_response": response,
            "response_type": "error",
            "citations": [],
            "node_history": ["response_generator"],
        }

    # Build retrieved context
    docs = state.get("retrieved_documents", [])
    retrieved_context = format_retrieved_documents(
        [dict(d) for d in docs]
    ) if docs else ""

    # Build conversation history (empty for now — M4 uses stateless generation)
    history: list[dict] = []

    messages = build_chat_messages(
        conversation_history=history,
        user_message=state["user_request"],
        retrieved_context=retrieved_context,
    )

    # Generate response
    full_response = ""
    try:
        async for token in client.chat(
            model=settings.llm_model,
            messages=messages,
            stream=True,
        ):
            full_response += token
    except Exception as e:
        logger.error("response_generator_llm_failed", error=str(e))
        full_response = f"I was unable to generate a response: {e}"

    citations = [dict(d) for d in docs]

    return {
        "final_response": full_response,
        "response_type": "text",
        "citations": citations,
        "node_history": ["response_generator"],
    }


async def stream_response(state: WorkflowState) -> AsyncIterator[str]:
    """
    Streaming version of response generation for the chat endpoint.
    Yields token strings directly.
    """
    settings = get_settings()
    client = get_ollama_client()

    if state.get("clarifications_needed"):
        questions = state["clarifications_needed"]
        yield "I need a few more details:\n\n"
        for q in questions:
            yield f"- {q}\n"
        return

    if state.get("error_details"):
        err = state["error_details"]
        yield f"I encountered an error: {err.get('message', 'Unknown error')}"
        return

    docs = state.get("retrieved_documents", [])
    retrieved_context = format_retrieved_documents(
        [dict(d) for d in docs]
    ) if docs else ""

    messages = build_chat_messages(
        conversation_history=[],
        user_message=state["user_request"],
        retrieved_context=retrieved_context,
    )

    async for token in client.chat(
        model=settings.llm_model,
        messages=messages,
        stream=True,
    ):
        yield token
