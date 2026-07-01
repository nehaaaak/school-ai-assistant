"""
Tool result models.

Every tool in app/tools/ returns one of these instead of a raw dict, so the
ToolRouter and ResponseGeneratorAgent can rely on a consistent, typed shape
regardless of which tool ran. 'data' holds the tool-specific payload as a
plain dict (kept loose here since each tool's data differs); 'summary'
holds derived fields (percentages, counts, status labels) computed in
Python — never by the LLM — so numbers are always exact.
"""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    tool: str
    student_id: str
    data: dict[str, Any]
    summary: dict[str, Any]
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())