"""
Sliding-window (short-term) conversation memory.

Backed by the 'conversations' / 'messages' tables (app/database/models.py).
Conversation.id IS the session_id — one row per chat session, created
lazily on the first message. Messages store role/content plus optional
metadata (intent, tools_used, execution_time_ms) so GET /chat/history
can return rich history without re-deriving anything.
"""

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import MemoryException
from app.core.logger import logger
from app.database.models import Conversation, Message, utc_now


async def _ensure_conversation(session: AsyncSession, session_id: str, student_id: str) -> None:
    """Creates the conversation row if it doesn't exist yet. Idempotent."""
    existing = await session.get(Conversation, session_id)
    if existing is None:
        session.add(Conversation(id=session_id, student_id=student_id))
        await session.flush()  # makes the FK visible to the Message insert below
    else:
        existing.updated_at = utc_now()


async def add_message(
    session: AsyncSession,
    session_id: str,
    student_id: str,
    role: str,
    content: str,
    intent: str | None = None,
    tools_used: list[str] | None = None,
    execution_time_ms: int | None = None,
) -> None:
    """
    Appends one message to the sliding window. Caller commits — this only
    flushes (see manager.save_turn(), which wraps a full turn in one
    transaction).

    Args:
        role: "user" | "assistant"
    """
    try:
        await _ensure_conversation(session, session_id, student_id)

        session.add(
            Message(
                conversation_id=session_id,
                role=role,
                content=content,
                intent=intent,
                tools_used=json.dumps(tools_used) if tools_used is not None else None,
                execution_time_ms=execution_time_ms,
            )
        )
        await session.flush()

    except Exception as e:
        logger.error(
            "Failed to add message to sliding window",
            extra={"session_id": session_id, "error": str(e)},
        )
        raise MemoryException(f"Failed to save message: {str(e)}")


async def get_recent(
    session: AsyncSession,
    session_id: str,
    limit: int,
) -> list[dict]:
    """
    Returns the last `limit` messages for this session, oldest first — the
    order Gemini's multi-turn `contents` expects (see
    gemini_client._build_contents).

    Returns: [{"role": "user"|"assistant", "content": str}, ...]
    Empty list for a brand-new session_id (no history yet) — never raises
    for that case.
    """
    try:
        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == session_id)
            .order_by(Message.timestamp.desc())
            .limit(limit)
        )
        rows = list(reversed(result.scalars().all()))
        return [{"role": r.role, "content": r.content} for r in rows]

    except Exception as e:
        logger.error(
            "Failed to read sliding window",
            extra={"session_id": session_id, "error": str(e)},
        )
        raise MemoryException(f"Failed to load recent messages: {str(e)}")


async def get_full_history(
    session: AsyncSession,
    session_id: str,
    limit: int = 20,
    offset: int = 0,
) -> list[Message]:
    """
    Returns raw Message rows (not the trimmed dict shape get_recent uses) —
    for GET /chat/history (Phase 8), which needs intent/tools_used/
    execution_time_ms/timestamp too, not just role/content.
    """
    try:
        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == session_id)
            .order_by(Message.timestamp.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    except Exception as e:
        logger.error(
            "Failed to read chat history",
            extra={"session_id": session_id, "error": str(e)},
        )
        raise MemoryException(f"Failed to load chat history: {str(e)}")