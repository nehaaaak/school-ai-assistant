"""
POST /chat — thin layer: validates the request shape, resolves
session_id/student_id defaults, delegates everything else to ChatService.
No agent/tool/memory logic lives here.
"""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.db import get_db
from app.models.requests import ChatRequest
from app.models.responses import ChatResponse
from app.services.chat_service import chat_service

router = APIRouter()
_settings = get_settings()


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, db: AsyncSession = Depends(get_db)) -> ChatResponse:
    session_id = payload.session_id or str(uuid.uuid4())
    student_id = payload.student_id or _settings.default_student_id

    result = await chat_service.process_message(payload.message, session_id, student_id, db)
    return ChatResponse(**result.model_dump(), session_id=session_id)