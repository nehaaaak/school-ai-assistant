"""
ResponseGeneratorAgent — turns one or more ToolResult objects into a
natural-language answer plus a short status label.

This agent never treats user-controlled text as data to act on — only the
already-validated, already-computed ToolResult objects coming out of
app/tools/*. Its job is narration, not calculation: every number in its
output must already exist somewhere in the tool data it was given.

Failure mode: unlike PlannerAgent, this does NOT propagate
AIServiceException. Per the project's "Absolute Fallback for Gemini" rule
— if tools already ran successfully and only the narration step fails,
the student should still see their (accurate) data rather than a 503.
"""

import json

from app.ai.gemini_client import generate
from app.core.exceptions import AIServiceException
from app.core.logger import logger
from app.models.agents import ResponderOutput
from app.models.memory import MemoryContext
from app.models.tool_results import ToolResult
from app.agents.prompts.responder_prompt import SYSTEM_PROMPT

VALID_STATUSES = {
    "Excellent", "Good", "Needs Improvement", "Critical",
    "Pending Action", "Info", "Mixed",
}


def _fallback_status(tool_results: list[ToolResult]) -> str:
    """Best-effort status when Gemini is unavailable — reuses whatever status-like
    field a tool's summary already computed, since that math never depended on the LLM."""
    for tr in tool_results:
        for key in ("status", "overall_grade"):
            value = tr.summary.get(key)
            if value:
                return value
    return "Info"


class ResponseGeneratorAgent:
    async def generate(
        self,
        message: str,
        intent: str,
        tool_results: list[ToolResult],
        requires_calculation: bool = False,
        memory_context: MemoryContext | None = None,
    ) -> ResponderOutput:
        """
        Args:
            message: the original user question.
            intent: the intent PlannerAgent resolved (passed through for prompt context).
            tool_results: outputs from every tool ToolRouter executed for this turn.
            requires_calculation: passed straight from the ExecutionPlan.
            memory_context: optional, used only so follow-ups read naturally —
                             never a source of facts/numbers.
        """
        payload = {
            "question": message,
            "intent": intent,
            "requires_calculation": requires_calculation,
            "tool_results": [tr.model_dump() for tr in tool_results],
        }

        history = (
            [m.model_dump() for m in memory_context.recent_messages]
            if memory_context
            else None
        )

        try:
            result = generate(
                prompt=json.dumps(payload, default=str),
                system_instruction=SYSTEM_PROMPT,
                max_tokens=600,
                temperature=0.2,
                thinking_budget=30,
                messages=history,
                response_schema=ResponderOutput,
            )
            output = ResponderOutput.model_validate_json(result.text)

            if output.status not in VALID_STATUSES:
                logger.warning(
                    "Responder returned non-standard status — falling back to data-derived status",
                    extra={"returned_status": output.status},
                )
                output.status = _fallback_status(tool_results)

            logger.info(
                "Response generated",
                extra={"intent": intent, "status": output.status, "tokens_used": result.tokens_used},
            )
            return output

        except AIServiceException as e:
            logger.error(
                "Gemini unavailable for response generation — returning raw data fallback",
                extra={"intent": intent, "error": str(e)},
            )
            return ResponderOutput(
                response="AI formatting unavailable, raw data returned.",
                status=_fallback_status(tool_results),
            )


response_generator_agent = ResponseGeneratorAgent()