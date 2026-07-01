"""
Episodic (long-term, cross-session) memory.

Backed by the `episodes` table. One episode = one user turn that resolved
to a tool call, with a short result_summary the next session can recall
without replaying the full message history. This is what enables
cross-session recall ("last week you asked about your Chemistry marks")
— the sliding window alone only covers the current session.
"""

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import MemoryException
from app.core.logger import logger
from app.database.models import Episode


async def save_episode(
    session: AsyncSession,
    session_id: str,
    student_id: str,
    query: str,
    intent: str,
    tools_used: list[str],
    result_summary: str,
) -> None:
    """
    Records one completed turn as an episode. Only call this for turns that
    actually executed a tool — guardrail refusals and clarification
    requests have nothing worth recalling, so manager.save_turn() skips
    this call for those.

    Caller commits; this only flushes.
    """
    try:
        session.add(
            Episode(
                session_id=session_id,
                student_id=student_id,
                query=query,
                intent=intent,
                tools_used=json.dumps(tools_used),
                result_summary=result_summary,
            )
        )
        await session.flush()

    except Exception as e:
        logger.error(
            "Failed to save episode",
            extra={"session_id": session_id, "student_id": student_id, "error": str(e)},
        )
        raise MemoryException(f"Failed to save episode: {str(e)}")


async def get_recent_episodes(
    session: AsyncSession,
    student_id: str,
    limit: int,
) -> list[Episode]:
    """
    Returns the student's most recent episodes across ALL sessions, newest
    first — deliberately not scoped to session_id, since the whole point
    is cross-session recall.
    """
    try:
        result = await session.execute(
            select(Episode)
            .where(Episode.student_id == student_id)
            .order_by(Episode.timestamp.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    except Exception as e:
        logger.error(
            "Failed to read episodic memory",
            extra={"student_id": student_id, "error": str(e)},
        )
        raise MemoryException(f"Failed to load past episodes: {str(e)}")