"""
ToolRouter — executes whichever tools an ExecutionPlan names, in parallel,
sharing one AsyncSession (every tool supports this via its `session` kwarg
— see app/tools/_shared.py). This is what makes Bonus 1 (multi-step task
execution) essentially free: the planner already lists every tool needed,
this just fires them concurrently.
"""

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException, ToolExecutionException
from app.core.logger import logger
from app.models.agents import ExecutionPlanParameters
from app.models.tool_results import ToolResult
from app.tools.attendance import attendance_tool
from app.tools.fees import fees_tool
from app.tools.homework import homework_tool
from app.tools.marks import marks_tool
from app.tools.timetable import timetable_tool
from app.tools.attendance_insights import attendance_insight_tool


# tool name -> (callable, parameter names it accepts from ExecutionPlanParameters).
# Field names match 1:1 by design (see app/models/agents.py) — no renaming needed.
_TOOL_REGISTRY: dict[str, tuple] = {
    "attendance": (attendance_tool, ("month", "year")),
    "marks": (marks_tool, ("subject",)),
    "fees": (fees_tool, ("status",)),
    "homework": (homework_tool, ("status", "due_within_days")),
    "timetable": (timetable_tool, ("day", "subject")),
    "attendance_insight": (attendance_insight_tool, ("target_percentage",)),
}


def _build_kwargs(tool_name: str, parameters: ExecutionPlanParameters) -> dict:
    _, accepted = _TOOL_REGISTRY[tool_name]
    return {name: getattr(parameters, name) for name in accepted}


class ToolRouter:
    async def execute(
        self,
        tools: list[str],
        parameters: ExecutionPlanParameters,
        student_id: str,
        session: AsyncSession,
    ) -> list[ToolResult]:
        """
        Runs every tool in `tools` concurrently against the same session.

        Partial-failure policy: if SOME tools succeed and others raise, the
        failures are logged and dropped — the turn proceeds with whatever
        data IS available (ResponseGeneratorAgent is instructed to state
        plainly when data is missing, never fabricate it). Only if EVERY
        requested tool fails does this re-raise.

        Raises:
            ToolExecutionException / StudentNotFoundException: only if
            every requested tool failed.
        """
        coros = [
            _TOOL_REGISTRY[name][0](student_id, **_build_kwargs(name, parameters), session=session)
            for name in tools
        ]

        raw_results = await asyncio.gather(*coros, return_exceptions=True)

        results: list[ToolResult] = []
        failures: list[tuple[str, Exception]] = []

        for tool_name, outcome in zip(tools, raw_results):
            if isinstance(outcome, Exception):
                failures.append((tool_name, outcome))
                logger.warning(
                    "Tool failed during multi-tool execution",
                    extra={"tool": tool_name, "error": str(outcome)},
                )
            else:
                results.append(outcome)

        if not results and failures:
            failing_tool, error = failures[0]
            if isinstance(error, AppException):
                raise error
            raise ToolExecutionException(str(error), tool_name=failing_tool)

        logger.info(
            "Tools executed",
            extra={
                "requested": tools,
                "succeeded": [r.tool for r in results],
                "failed": [name for name, _ in failures],
            },
        )
        return results


tool_router = ToolRouter()