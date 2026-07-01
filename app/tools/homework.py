"""
Homework tool.

Handles queries like: "What homework is pending?", "Show today's homework",
"What assignments are due tomorrow?"
"""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StudentNotFoundException, ToolExecutionException
from app.database.db import AsyncSessionLocal
from app.database.models import Homework
from app.models.tool_results import ToolResult
from app.tools._shared import ensure_student_exists


def _days_until(due_date_iso: str, today: date) -> int:
    due = datetime.strptime(due_date_iso, "%Y-%m-%d").date()
    return (due - today).days


async def homework_tool(
    student_id: str,
    status: str | None = None,
    due_within_days: int | None = None,
    session: AsyncSession | None = None,
) -> ToolResult:
    """
    Args:
        student_id: e.g. "S001"
        status: optional filter — "pending" | "submitted" | "overdue".
        due_within_days: optional, only include items due within N days
                          from today (e.g. 1 for "due tomorrow", 7 for "this week").
                          Ignored for already-submitted items.
    """
    own_session = session is None
    session = session or AsyncSessionLocal()

    try:
        await ensure_student_exists(session, student_id)
        query = select(Homework).where(Homework.student_id == student_id)

        if status:
            query = query.where(Homework.status == status.lower())

        query = query.order_by(Homework.due_date)

        result = await session.execute(query)
        rows = result.scalars().all()

        records = [
            {
                "subject": r.subject,
                "description": r.description,
                "assigned_date": r.assigned_date,
                "due_date": r.due_date,
                "status": r.status,
            }
            for r in rows
        ]

        today = date.today()

        for r in records:
            r["days_until_due"] = _days_until(r["due_date"], today)

        if due_within_days is not None:
            records = [
                r for r in records
                if r["status"] != "submitted" and 0 <= r["days_until_due"] <= due_within_days
            ]

        if not records:
            return ToolResult(
                tool="homework",
                student_id=student_id,
                data={"records": [], "filter": {"status": status, "due_within_days": due_within_days}},
                summary={
                    "total_records": 0,
                    "pending_count": 0,
                    "overdue_count": 0,
                    "due_tomorrow_count": 0,
                    "message": "No homework records found for the given filters.",
                },
            )

        pending = [r for r in records if r["status"] == "pending"]
        overdue = [r for r in records if r["status"] == "overdue"]
        submitted = [r for r in records if r["status"] == "submitted"]
        due_tomorrow = [r for r in records if r["status"] == "pending" and r["days_until_due"] == 1]
        due_today = [r for r in records if r["status"] == "pending" and r["days_until_due"] == 0]

        return ToolResult(
            tool="homework",
            student_id=student_id,
            data={
                "records": records,
                "filter": {"status": status, "due_within_days": due_within_days},
                "pending_records": pending,
                "overdue_records": overdue,
            },
            summary={
                "total_records": len(records),
                "pending_count": len(pending),
                "overdue_count": len(overdue),
                "submitted_count": len(submitted),
                "due_today_count": len(due_today),
                "due_tomorrow_count": len(due_tomorrow),
                "checked_on": today.isoformat(),
            },
        )

    except StudentNotFoundException:
        raise

    except Exception as e:
        raise ToolExecutionException(
            f"Failed to retrieve homework: {str(e)}",
            tool_name="homework",
        )

    finally:
        if own_session:
            await session.close()