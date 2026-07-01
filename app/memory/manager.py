"""
Unified memory interface — the only memory-layer module agents/services
should import directly. sliding_window.py and episodic.py are internal
collaborators, kept separate per-table for testability, same way your
tools each own their own table.
"""

import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logger import logger
from app.memory import episodic, sliding_window
from app.models.memory import MemoryContext, PastEpisode, RecentMessage

_settings = get_settings()


class MemoryManager:
    """Reads/writes both sliding-window and episodic memory through one interface."""

    async def get_context(
        self,
        session: AsyncSession,
        session_id: str,
        student_id: str,
    ) -> MemoryContext:
        """
        Loads everything PlannerAgent/ResponseGeneratorAgent need: recent
        turns in THIS session, plus relevant past episodes from ANY
        session for this student. Safe on a brand-new session_id — both
        lists come back empty rather than raising.
        """
        recent_raw = await sliding_window.get_recent(
            session, session_id, limit=_settings.sliding_window_size
        )
        episodes_raw = await episodic.get_recent_episodes(
            session, student_id, limit=_settings.episodic_context_count
        )

        context = MemoryContext(
            recent_messages=[RecentMessage(**m) for m in recent_raw],
            past_episodes=[
                PastEpisode(
                    query=e.query,
                    intent=e.intent,
                    tools_used=json.loads(e.tools_used) if e.tools_used else [],
                    result_summary=e.result_summary,
                    timestamp=e.timestamp.isoformat(),
                )
                for e in episodes_raw
            ],
        )

        logger.info(
            "Memory context loaded",
            extra={
                "session_id": session_id,
                "student_id": student_id,
                "recent_message_count": len(context.recent_messages),
                "past_episode_count": len(context.past_episodes),
            },
        )
        return context

    async def save_turn(
        self,
        session: AsyncSession,
        session_id: str,
        student_id: str,
        user_message: str,
        assistant_message: str,
        intent: str | None = None,
        tools_used: list[str] | None = None,
        execution_time_ms: int | None = None,
        episode_summary: str | None = None,
    ) -> None:
        """
        Saves one full turn to both memory layers. Caller (ChatService,
        Phase 7) commits the session afterward — this keeps the memory
        write inside the same transaction as the rest of the turn.

        episode_summary: pass None to skip writing an episode (guardrail
        refusals, clarification requests). Pass a short summary string
        for any turn that actually ran a tool, e.g.
        "Checked attendance: 87.3%, status Good".
        """
        await sliding_window.add_message(
            session, session_id, student_id, role="user", content=user_message
        )
        await sliding_window.add_message(
            session,
            session_id,
            student_id,
            role="assistant",
            content=assistant_message,
            intent=intent,
            tools_used=tools_used,
            execution_time_ms=execution_time_ms,
        )

        if episode_summary is not None and intent is not None:
            await episodic.save_episode(
                session,
                session_id=session_id,
                student_id=student_id,
                query=user_message,
                intent=intent,
                tools_used=tools_used or [],
                result_summary=episode_summary,
            )

        logger.info(
            "Turn saved to memory",
            extra={
                "session_id": session_id,
                "student_id": student_id,
                "intent": intent,
                "episode_saved": episode_summary is not None,
            },
        )


memory_manager = MemoryManager()