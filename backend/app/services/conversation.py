"""
Conversation management service.

Handles creating conversations, appending messages, and loading
conversation history for the chat context window.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import get_logger
from app.database.models import Conversation, Message

logger = get_logger(__name__)


async def get_or_create_conversation(
    db: AsyncSession,
    conversation_id: Optional[str],
    first_message: str,
) -> Conversation:
    """
    Load an existing conversation or create a new one.
    Sets the title from the first message (truncated to 60 chars).
    """
    if conversation_id:
        result = await db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        conversation = result.scalar_one_or_none()
        if conversation:
            return conversation

    # Create new conversation
    title = first_message[:60] + ("…" if len(first_message) > 60 else "")
    conversation = Conversation(
        id=str(uuid.uuid4()),
        title=title,
    )
    db.add(conversation)
    await db.flush()
    logger.info("conversation_created", conversation_id=conversation.id)
    return conversation


async def append_message(
    db: AsyncSession,
    conversation_id: str,
    role: str,
    content: str,
    metadata: Optional[dict] = None,
) -> Message:
    """Add a message to a conversation and update the conversation timestamp."""
    message = Message(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role=role,
        content=content,
        metadata_json=json.dumps(metadata) if metadata else None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(message)

    # Touch updated_at on the conversation
    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()
    if conversation:
        conversation.updated_at = datetime.now(timezone.utc)

    await db.flush()
    return message


async def get_conversation_history(
    db: AsyncSession,
    conversation_id: str,
    limit: int = 20,
) -> list[dict]:
    """
    Return the last `limit` messages as a list of dicts suitable for
    passing to the LLM as conversation history.
    """
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    messages = result.scalars().all()
    # Return in chronological order (oldest first)
    return [
        {"role": m.role, "content": m.content}
        for m in reversed(messages)
        if m.role in ("user", "assistant")
    ]


async def get_conversation_with_messages(
    db: AsyncSession,
    conversation_id: str,
) -> Optional[Conversation]:
    """Load a conversation with all its messages."""
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages))
    )
    return result.scalar_one_or_none()


async def list_conversations(
    db: AsyncSession,
    limit: int = 50,
) -> list[Conversation]:
    """Return recent conversations ordered by most recently updated."""
    result = await db.execute(
        select(Conversation)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())
