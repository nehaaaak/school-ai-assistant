"""
Timetable tool.

Handles queries like: "Show tomorrow's timetable", "What is my first class
today?", "When is my Mathematics class?"

Timetable is keyed by class+section (not student_id) since it's shared
across all students in a class — we still require student_id as input to
resolve which class/section the student belongs to, and to keep the tool
interface consistent with every other tool.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StudentNotFoundException, ToolExecutionException
from app.database.db import AsyncSessionLocal
from app.database.models import Student, Timetable
from app.models.tool_results import ToolResult
from app.tools._shared import ensure_student_exists


_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _resolve_day_name(day: str | None) -> str | None:
    """Maps 'today' / 'tomorrow' / explicit day names to a weekday name. None = full week."""
    if day is None:
        return None
    day_lower = day.strip().lower()
    today = date.today()
    if day_lower == "today":
        return _WEEKDAYS[today.weekday()]
    if day_lower == "tomorrow":
        return _WEEKDAYS[(today.weekday() + 1) % 7]
    for wd in _WEEKDAYS:
        if wd.lower() == day_lower:
            return wd
    return None  # unrecognized — caller treats as "show full week"


async def timetable_tool(
    student_id: str,
    day: str | None = None,
    subject: str | None = None,
    session: AsyncSession | None = None,
) -> ToolResult:
    """
    Args:
        student_id: e.g. "S001" — used to resolve class/section.
        day: optional — "today", "tomorrow", a weekday name (e.g. "Monday"),
             or None for the full week.
        subject: optional — filters to a specific subject (e.g. "Mathematics"),
                 useful for "when is my Mathematics class?" queries.
    """
    own_session = session is None
    session = session or AsyncSessionLocal()

    try:
        await ensure_student_exists(session, student_id)

        student_result = await session.execute(
            select(Student).where(Student.id == student_id)
        )
        student = student_result.scalar_one()

        class_name = student.class_name
        section = student.section

        resolved_day = _resolve_day_name(day)

        query = select(Timetable).where(
            Timetable.class_name == class_name,
            Timetable.section == section,
        )

        if resolved_day:
            query = query.where(Timetable.day_of_week == resolved_day)

        if subject:
            query = query.where(
                func.lower(Timetable.subject).like(f"%{subject.lower()}%")
            )

        # query = query.order_by(
        #     Timetable.day_of_week,
        #     Timetable.start_time,
        # )

        result = await session.execute(query)
        rows = result.scalars().all()

        records = [
            {
                "subject": r.subject,
                "teacher": r.teacher,
                "day_of_week": r.day_of_week,
                "start_time": r.start_time,
                "end_time": r.end_time,
                "room": r.room,
            }
            for r in rows
        ]

        # Sort by weekday order, then start_time, for stable weekly display
        weekday_order = {d: i for i, d in enumerate(_WEEKDAYS)}
        records.sort(key=lambda r: (weekday_order.get(r["day_of_week"], 99), r["start_time"]))

        if not records:
            return ToolResult(
                tool="timetable",
                student_id=student_id,
                data={"records": [], "filter": {"day": day, "subject": subject}},
                summary={
                    "total_periods": 0,
                    "message": "No timetable entries found for the given filters.",
                },
            )

        first_period = records[0]
        last_period = records[-1]

        return ToolResult(
            tool="timetable",
            student_id=student_id,
            data={
                "records": records,
                "filter": {"day": day, "resolved_day": resolved_day, "subject": subject},
                "class_name": class_name,
                "section": section,
            },
            summary={
                "total_periods": len(records),
                "first_class": f"{first_period['subject']} at {first_period['start_time']}",
                "last_class": f"{last_period['subject']} ends at {last_period['end_time']}",
                "days_covered": sorted(
                    set(r["day_of_week"] for r in records),
                    key=lambda d: weekday_order.get(d, 99),
                ),
            },
        )

    except StudentNotFoundException:
        raise

    except Exception as e:
        raise ToolExecutionException(
            f"Failed to retrieve timetable: {str(e)}",
            tool_name="timetable",
        )

    finally:
        if own_session:
            await session.close()