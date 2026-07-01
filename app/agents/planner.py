"""
PlannerAgent — turns a natural-language query into a structured
ExecutionPlan (intent, tools to call, parameters, reasoning).

This is the single point where the LLM decides WHICH of the 5 ERP tools
to call and with what arguments. Tools themselves are pure functions with
zero LLM awareness — all "AI reasoning" about intent lives here.

Failure mode: if Gemini is fully down, this raises AIServiceException
(503) and the turn fails fast — we never fabricate a plan, per the
project's "Absolute Fallback for Gemini" rule. (Contrast with
ResponseGeneratorAgent, which degrades gracefully instead — see
app/agents/responder.py.)
"""

from app.ai.gemini_client import generate
from app.core.exceptions import InvalidQueryException
from app.core.logger import logger
from app.models.agents import ExecutionPlan
from app.models.memory import MemoryContext
from app.agents.prompts.planner_prompt import build_planner_system_prompt


KNOWN_TOOLS = {"attendance", "marks", "fees", "homework", "timetable", "attendance_insight"}


class PlannerAgent:
    async def plan(self, message: str, memory_context: MemoryContext | None = None) -> ExecutionPlan:
        """
        Args:
            message: the current user query.
            memory_context: optional recent messages + past episodes, used only
                             to resolve references like "that subject" — see
                             RULES in the system prompt.

        Raises:
            InvalidQueryException: if Gemini's plan references an unknown tool
                                    name, or the response fails schema validation.
            AIServiceException: if Gemini is unavailable (propagates from
                                 gemini_client.generate — not caught here).
        """
        history = (
            [m.model_dump() for m in memory_context.recent_messages]
            if memory_context
            else None
        )

        result = generate(
            prompt=message,
            system_instruction=build_planner_system_prompt(),
            max_tokens=850,
            temperature=0.1,
            thinking_budget=50,
            messages=history,
            response_schema=ExecutionPlan,
        )

        try:
            plan = ExecutionPlan.model_validate_json(result.text)
        except Exception as e:
            logger.error(
                "Planner returned invalid plan JSON",
                extra={"raw_text": result.text[:500], "error": str(e)},
            )
            raise InvalidQueryException("Could not understand the request.")

        unknown = set(plan.tools) - KNOWN_TOOLS
        if unknown:
            logger.error(
                "Planner referenced unknown tool(s)",
                extra={"unknown_tools": sorted(unknown), "plan": plan.model_dump()},
            )
            raise InvalidQueryException(f"Planner referenced unknown tool(s): {sorted(unknown)}")

        logger.info(
            "Plan generated",
            extra={
                "intent": plan.intent,
                "tools": plan.tools,
                "is_multi_tool": plan.is_multi_tool,
                "requires_calculation": plan.requires_calculation,
                "clarification_needed": plan.clarification_needed,
                "tokens_used": result.tokens_used,
            },
        )
        return plan


planner_agent = PlannerAgent()