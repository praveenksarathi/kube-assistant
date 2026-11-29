"""
Chat endpoint with Server-Sent Events streaming.

POST /api/v1/chat                   — send a message, receive SSE stream
GET  /api/v1/conversations          — list conversations
GET  /api/v1/conversations/{id}     — get conversation with messages
DELETE /api/v1/conversations/{id}   — delete conversation

The chat endpoint runs the full LangGraph agent workflow and streams
SSE events as the graph progresses:
  status  — node transitions (intent_classifier, rag_retriever, etc.)
  token   — LLM output tokens
  error   — structured error
  done    — stream complete with citations and conversation_id
"""

import json
import uuid
from typing import AsyncIterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import DbSession
from app.core.config import get_settings
from app.core.exceptions import OllamaUnavailableError
from app.core.logging import get_logger
from app.schemas.chat import (
    ChatRequest,
    ConversationListItem,
    ConversationListResponse,
    ConversationResponse,
    MessageResponse,
)
from app.services.conversation import (
    append_message,
    get_conversation_history,
    get_conversation_with_messages,
    get_or_create_conversation,
    list_conversations,
)

router = APIRouter(tags=["Chat"])
logger = get_logger(__name__)

# Node-to-human-readable status messages shown in the UI
_NODE_STATUS = {
    "intent_classifier": "Understanding your request…",
    "context_resolver": "Resolving cluster context…",
    "rag_retriever": "Searching knowledge base…",
    "response_generator": "Generating response…",
    "app_analyser": "Analysing application…",
    "deployment_planner": "Planning deployment…",
    "manifest_generator": "Generating manifests…",
    "manifest_validator": "Validating manifests…",
    "approval_manager": "Preparing approval request…",
    "kubernetes_executor": "Applying to cluster…",
    "deployment_verifier": "Verifying rollout…",
    "troubleshooter": "Analysing failure…",
}


def _sse_event(event: str, data: dict) -> str:
    """Format a single SSE event string."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _run_agent_stream(
    message: str,
    conversation_id: str,
    db: AsyncSession,
) -> AsyncIterator[str]:
    """
    Run the LangGraph agent workflow and yield SSE events.

    Flow:
    1. Load conversation history
    2. Persist user message
    3. Build initial workflow state
    4. Stream graph execution, emitting status events per node
    5. Stream LLM tokens from the response_generator node
    6. Persist assistant response
    7. Emit done event with citations
    """
    from app.agents.graph import get_graph
    from app.agents.state import make_initial_state
    from app.agents.nodes.response_generator import stream_response

    settings = get_settings()

    # Load conversation history for context
    history = await get_conversation_history(db, conversation_id)

    # Persist user message
    await append_message(db, conversation_id, "user", message)
    await db.commit()

    # Build initial state
    workflow_id = str(uuid.uuid4())
    state = make_initial_state(
        conversation_id=conversation_id,
        workflow_id=workflow_id,
        user_request=message,
    )

    graph = get_graph()

    # Run graph nodes up to (but not including) response_generator
    # We stream the response_generator separately to get token-level streaming
    final_state = state
    try:
        async for event in graph.astream(state, stream_mode="updates"):
            for node_name, node_output in event.items():
                if node_name == "response_generator":
                    # Skip — we'll re-run streaming version below
                    final_state = {**final_state, **node_output}
                    continue

                # Emit status event for each node transition
                status_msg = _NODE_STATUS.get(node_name, f"Running {node_name}…")
                yield _sse_event("status", {"message": status_msg, "node": node_name})

                # Special handling: approval_manager needs db session and
                # emits an approval_required SSE event
                if node_name == "approval_manager":
                    # Re-run with db session to persist the deployment record
                    from app.agents.nodes.approval_manager import approval_manager_node
                    node_output = await approval_manager_node(
                        {**final_state, **node_output}, db_session=db
                    )
                    # Emit the approval_required event to the frontend
                    exec_plan = node_output.get("execution_plan") or {}
                    approval_req = exec_plan.get("approval_request", {})
                    if approval_req:
                        yield _sse_event("approval_required", approval_req)

                # Merge node output into state
                final_state = {**final_state, **node_output}

    except Exception as e:
        import traceback
        logger.error(
            "agent_graph_error",
            error=str(e),
            error_type=type(e).__name__,
            traceback=traceback.format_exc(),
        )
        yield _sse_event("error", {
            "error_code": "AGENT_ERROR",
            "message": f"Agent workflow error: {type(e).__name__}: {e}",
        })
        return

    # Stream the LLM response with token-level events
    yield _sse_event("status", {"message": "Generating response…", "node": "response_generator"})

    full_response = ""
    try:
        async for token in stream_response(final_state):
            full_response += token
            yield _sse_event("token", {"content": token})
    except OllamaUnavailableError as e:
        yield _sse_event("error", {"error_code": "OLLAMA_UNAVAILABLE", "message": str(e)})
        return
    except Exception as e:
        import traceback
        logger.error(
            "response_stream_error",
            error=str(e),
            error_type=type(e).__name__,
            traceback=traceback.format_exc(),
        )
        yield _sse_event("error", {
            "error_code": "STREAM_ERROR",
            "message": f"{type(e).__name__}: {e}",
        })
        return

    # Persist assistant response with citations metadata
    citations = final_state.get("citations", [])
    intent = final_state.get("intent", "unknown")
    await append_message(
        db, conversation_id, "assistant", full_response,
        metadata={"citations": citations, "intent": intent} if (citations or intent) else None,
    )
    await db.commit()

    yield _sse_event("done", {
        "conversation_id": conversation_id,
        "message_length": len(full_response),
        "intent": intent,
        "citations": citations,
    })


@router.post("/chat")
async def chat(request: ChatRequest, db: DbSession) -> StreamingResponse:
    """
    Send a message and receive a streaming response via Server-Sent Events.

    Events emitted:
    - status  — agent node transitions
    - token   — LLM output token chunks
    - error   — error details
    - done    — stream complete with intent, citations, conversation_id
    """
    conversation = await get_or_create_conversation(
        db, request.conversation_id, request.message
    )
    await db.commit()

    conversation_id = conversation.id

    logger.info(
        "chat_request",
        conversation_id=conversation_id,
        message_length=len(request.message),
    )

    async def stream_with_own_session():
        from app.database.engine import get_session_factory
        factory = get_session_factory()
        async with factory() as session:
            async for chunk in _run_agent_stream(request.message, conversation_id, session):
                yield chunk

    return StreamingResponse(
        stream_with_own_session(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-ID": conversation_id,
        },
    )


@router.get("/conversations", response_model=ConversationListResponse)
async def get_conversations(db: DbSession) -> ConversationListResponse:
    """List all conversations ordered by most recently updated."""
    conversations = await list_conversations(db)
    return ConversationListResponse(
        conversations=[
            ConversationListItem(
                id=c.id,
                title=c.title,
                created_at=c.created_at.isoformat(),
                updated_at=c.updated_at.isoformat(),
            )
            for c in conversations
        ]
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(conversation_id: str, db: DbSession) -> ConversationResponse:
    """Get a conversation with all its messages."""
    conversation = await get_conversation_with_messages(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return ConversationResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at.isoformat(),
        updated_at=conversation.updated_at.isoformat(),
        messages=[
            MessageResponse(
                id=m.id,
                role=m.role,
                content=m.content,
                created_at=m.created_at.isoformat(),
            )
            for m in sorted(conversation.messages, key=lambda x: x.created_at)
        ],
    )


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str, db: DbSession) -> None:
    """Delete a conversation and all its messages."""
    from sqlalchemy import delete as sql_delete
    from app.database.models import Message, Conversation

    conversation = await get_conversation_with_messages(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    await db.execute(
        sql_delete(Message).where(Message.conversation_id == conversation_id)
    )
    await db.execute(
        sql_delete(Conversation).where(Conversation.id == conversation_id)
    )
    await db.commit()
