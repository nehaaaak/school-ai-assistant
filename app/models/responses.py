from pydantic import BaseModel

from app.models.agents import ERPResponse


class ChatResponse(ERPResponse):
    """API-level wrapper around ERPResponse — adds session_id so the client
    can continue the conversation in subsequent /chat calls."""
    session_id: str


class HistoryMessageResponse(BaseModel):
    role: str
    content: str
    intent: str | None = None
    tools_used: list[str] | None = None
    execution_time_ms: int | None = None
    timestamp: str


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: list[HistoryMessageResponse]