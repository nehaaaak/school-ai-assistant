"""
Guardrail-layer models.
"""

from pydantic import BaseModel


class GuardrailResult(BaseModel):
    """
    Returned only by the topic-relevance check, which deliberately does NOT
    raise — an off-topic question isn't an error, it's a valid 200 response
    the assistant gives directly (skipping planner/tools entirely). Every
    other guardrail failure (empty, too long, injection) raises
    GuardrailException instead, since those ARE genuine error states.
    """

    is_relevant: bool
    refusal_message: str | None = None