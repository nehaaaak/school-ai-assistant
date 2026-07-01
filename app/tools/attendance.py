"""
Attendance tool.

Handles queries like: "Show my attendance", "What is my attendance
percentage?", "How many classes did I miss this month?"

All percentage/count math happens here in Python — the LLM never computes
attendance numbers, it only narrates what this tool already calculated.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StudentNotFoundException, ToolExecutionException
from app.database.db import AsyncSessionLocal
from app.database.models import Attendance
from app.tools._shared import ensure_student_exists
from app.models.tool_results import ToolResult


def _status_label(percentage: float) -> str:
    if percentage >= 90:
        return "Excellent"
    if percentage >= 75:
        return "Good"
    if percentage >= 60:
        return "Needs Improvement"
    return "Critical"


async def attendance_tool(
    student_id: str,
    month: int | None = None,
    year: int | None = None,
    session: AsyncSession | None = None,
) -> "ToolResult":
    """
    Args:
        student_id: e.g. "S001"
        month: optional 1-12, filters to a specific calendar month.
               If None, returns attendance across all available records.
        year: optional, used together with month. Defaults to current year
              if month is given but year is not.
        session: optional existing AsyncSession (e.g. shared across a
                 multi-tool call by the ToolRouter). A new one is opened
                 and closed automatically if not provided.
    """
    own_session = session is None
    session = session or AsyncSessionLocal()
    try:
        await ensure_student_exists(session, student_id)

        query = select(Attendance).where(Attendance.student_id == student_id)

        if month is not None:
            if year is None:
                year = date.today().year
            month_prefix = f"{year:04d}-{month:02d}"
            query = query.where(Attendance.date.like(f"{month_prefix}%"))

        query = query.order_by(Attendance.date)
        result = await session.execute(query)
        rows = result.scalars().all()

        records = [
            {"date": r.date, "status": r.status, "subject": r.subject} for r in rows
        ]
        total = len(records)

        if total == 0:
            return ToolResult(
                tool="attendance",
                student_id=student_id,
                data={"records": [], "filter": {"month": month, "year": year}},
                summary={
                    "total_days": 0,
                    "present": 0,
                    "absent": 0,
                    "late": 0,
                    "percentage": 0.0,
                    "status": "No Data",
                    "message": "No attendance records found for the given period.",
                },
            )

        present = sum(1 for r in records if r["status"] == "present")
        late = sum(1 for r in records if r["status"] == "late")
        absent = sum(1 for r in records if r["status"] == "absent")
        # "present" counts fully toward attendance; "late" counts as half-attended
        effective_present = present + (late * 0.5)
        percentage = round((effective_present / total) * 100, 1)

        absent_dates = [r["date"] for r in records if r["status"] == "absent"]
        late_dates = [r["date"] for r in records if r["status"] == "late"]

        return ToolResult(
            tool="attendance",
            student_id=student_id,
            data={
                "records": records,
                "filter": {"month": month, "year": year},
                "absent_dates": absent_dates,
                "late_dates": late_dates,
            },
            summary={
                "total_days": total,
                "present": present,
                "absent": absent,
                "late": late,
                "percentage": percentage,
                "status": _status_label(percentage),
            },
        )

    except StudentNotFoundException:
        raise
    except Exception as e:
        raise ToolExecutionException(
            f"Failed to retrieve attendance: {str(e)}", tool_name="attendance"
        )
    finally:
        if own_session:
            await session.close()