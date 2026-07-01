"""
Memory layer models.

MemoryContext is what MemoryManager.get_context() returns to the agents —
a single typed bundle combining short-term (sliding window) and long-term
(episodic) memory, so PlannerAgent/ResponseGeneratorAgent don't need to
know anything about the underlying tables.
"""

from pydantic import BaseModel


class RecentMessage(BaseModel):
    role: str          # "user" | "assistant"
    content: str


class PastEpisode(BaseModel):
    query: str
    intent: str
    tools_used: list[str]
    result_summary: str
    timestamp: str      # ISO format


class MemoryContext(BaseModel):
    recent_messages: list[RecentMessage]
    past_episodes: list[PastEpisode]