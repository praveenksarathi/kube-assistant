"""
Chat endpoint with Server-Sent Events streaming.

POST /api/v1/chat        — send a message, receive SSE stream
GET  /api/v1/conversations      — list conversations
GET  /api/v1/conversations/{id} — get conversation with messages
DELETE /api/v1/conversations/{id} — delete conversation
"""

import json
import uuid
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import DbSession
from app.core.config import get_settings
from app.core.exceptions import OllamaUnavailableError
from app.core.logging import get_logger
from app.database.engine import get_db
from app.llm.client import get_ollama_client
from app.llm.prompts import build_chat_messages, format_retrieved_documents
from app.schemas.chat import (
    ChatRequest,
    ConversationListResponse,
    ConversationListItem,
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


def _sse_event(event: str, data: dict) -> str:
    """Format a single SSE event."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _stream_chat(
    message: str,
    conversation_id: str,
    db: AsyncSession,
) -> AsyncIterator[str]:
    """
    Core streaming generator:
    1. Load conversation history
    2. Persist user message
    3. Retrieve relevant documents from Qdrant (RAG)
    4. Build prompt with retrieved context
    5. Stream tokens from Ollama
    6. Persist complete assistant response
    7. Send done event with citations
    """
    settings = get_settings()
    client = get_ollama_client()

    # Load history
    history = await get_conversation_history(db, conversation_id)

    # Persist user message
    await append_message(db, conversation_id, "user", message)
    await db.commit()

    # RAG retrieval
    retrieved_docs = []
    retrieved_context = ""
    yield _sse_event("status", {"message": "Searching knowledge base…", "node": "rag"})
    try:
        from app.rag.retrieval.retriever import retrieve
        retrieved_docs = await retrieve(query=message, top_k=settings.rag_top_k_final)
        if retrieved_docs:
            retrieved_context = format_retrieved_documents(
                [d.to_dict() for d in retrieved_docs]
            )
            logger.debug("rag_retrieved", count=len(retrieved_docs))
    except Exception as e:
        # RAG failure is non-fatal — fall back to LLM-only
        logger.warning("rag_retrieval_failed", error=str(e))

    # Build messages for Ollama
    yield _sse_event("status", {"message": "Generating response…", "node": "llm"})
    messages = build_chat_messages(
        conversation_history=history,
        user_message=message,
        retrieved_context=retrieved_context,
    )

    # Stream tokens
    full_response = ""
    try:
        async for token in client.chat(
            model=settings.llm_model,
            messages=messages,
            stream=True,
        ):
            full_response += token
            yield _sse_event("token", {"content": token})

    except OllamaUnavailableError as e:
        yield _sse_event("error", {
            "error_code": "OLLAMA_UNAVAILABLE",
            "message": str(e),
        })
        return
    except Exception as e:
        import traceback
        logger.error("chat_stream_error", error=str(e), error_type=type(e).__name__, traceback=traceback.format_exc())
        yield _sse_event("error", {
            "error_code": "STREAM_ERROR",
            "message": f"{type(e).__name__}: {str(e)}" or "An error occurred while generating the response.",
        })
        return

    # Persist assistant response with citation metadata
    citations = [d.to_dict() for d in retrieved_docs]
    await append_message(
        db, conversation_id, "assistant", full_response,
        metadata={"citations": citations} if citations else None,
    )
    await db.commit()

    yield _sse_event("done", {
        "conversation_id": conversation_id,
        "message_length": len(full_response),
        "citations": citations,
    })


@router.post("/chat")
async def chat(request: ChatRequest, db: DbSession) -> StreamingResponse:
    """
    Send a message and receive a streaming response via Server-Sent Events.

    The response stream contains events:
    - `status`  — workflow step updates
    - `token`   — LLM output token chunks
    - `error`   — error details
    - `done`    — stream complete with conversation_id
    """
    # Get or create conversation outside the stream so we can return the ID in headers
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
        """Run the stream with its own DB session, independent of the request session."""
        from app.database.engine import get_session_factory
        factory = get_session_factory()
        async with factory() as session:
            async for chunk in _stream_chat(request.message, conversation_id, session):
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
