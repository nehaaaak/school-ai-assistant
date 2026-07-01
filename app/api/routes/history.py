"""
GET /chat/history — past messages for a session, oldest first. Thin
layer: reads directly from sliding-window memory; no agents/tools
involved in a pure history lookup.
"""

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.memory import sliding_window
from app.models.responses import ChatHistoryResponse, HistoryMessageResponse

router = APIRouter()


@router.get("/chat/history", response_model=ChatHistoryResponse)
async def get_history(
    session_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ChatHistoryResponse:
    rows = await sliding_window.get_full_history(db, session_id, limit=limit, offset=offset)

    messages = [
        HistoryMessageResponse(
            role=r.role,
            content=r.content,
            intent=r.intent,
            tools_used=json.loads(r.tools_used) if r.tools_used else None,
            execution_time_ms=r.execution_time_ms,
            timestamp=r.timestamp.isoformat(),
        )
        for r in reversed(rows)  # get_full_history returns newest-first; reversed for natural reading order
    ]
    return ChatHistoryResponse(session_id=session_id, messages=messages)