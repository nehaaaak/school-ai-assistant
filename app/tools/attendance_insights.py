"""
Attendance insight tool (Bonus feature).

Pure Python projection over the same records attendance_tool already
queries — answers "can I reach X% attendance by the end of the semester?"
with real math, not an LLM guess. The LLM only narrates the result.

SEMESTER_REMAINING_CLASSES (config.py) is a documented mock-data
assumption standing in for a real academic calendar, which this ERP mock
doesn't model. That keeps the projection honest: a stated assumption,
not a number invented mid-response.
"""

import math

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ToolExecutionException
from app.database.db import AsyncSessionLocal
from app.models.tool_results import ToolResult
from app.tools.attendance import attendance_tool

_settings = get_settings()


async def attendance_insight_tool(
    student_id: str,
    target_percentage: float | None = None,
    session: AsyncSession | None = None,
) -> "ToolResult":
    """
    Args:
        student_id: e.g. "S001"
        target_percentage: goal to project against. Defaults to 90.0.
        session: optional shared AsyncSession.
    """
    target = target_percentage or 90.0
    own_session = session is None
    session = session or AsyncSessionLocal()
    try:
        base = await attendance_tool(student_id, session=session)

        total = base.summary.get("total_days", 0)
        present = base.summary.get("present", 0)
        late = base.summary.get("late", 0)
        current_pct = base.summary.get("percentage", 0.0)
        # Matches attendance_tool's own math exactly: late counts as half-attended.
        effective_present = present + (late * 0.5)

        remaining = _settings.semester_remaining_classes
        projected_total = total + remaining

        if projected_total == 0:
            return ToolResult(
                tool="attendance_insight",
                student_id=student_id,
                data={"target_percentage": target, "assumed_remaining_classes": remaining},
                summary={
                    "feasible": None,
                    "status": "No Data",
                    "message": "No attendance history available to project from.",
                },
            )

        required_effective_total = (target / 100) * projected_total
        additional_needed = max(0, math.ceil(required_effective_total - effective_present))
        feasible = additional_needed <= remaining
        max_achievable_pct = round(((effective_present + remaining) / projected_total) * 100, 1)

        return ToolResult(
            tool="attendance_insight",
            student_id=student_id,
            data={
                "current_present": present,
                "current_late": late,
                "current_total_classes": total,
                "current_percentage": current_pct,
                "assumed_remaining_classes": remaining,
                "target_percentage": target,
            },
            summary={
                "feasible": feasible,
                "classes_needed_from_remaining": min(additional_needed, remaining),
                "classes_can_afford_to_miss": max(0, remaining - additional_needed),
                "max_achievable_percentage": max_achievable_pct,
                "status": "Good" if feasible else "Needs Improvement",
            },
        )

    except Exception as e:
        raise ToolExecutionException(
            f"Failed to compute attendance insight: {str(e)}", tool_name="attendance_insight"
        )
    finally:
        if own_session:
            await session.close()