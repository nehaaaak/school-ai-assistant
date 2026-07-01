"""
Marks tool.

Handles queries like: "Show my Mathematics marks", "Which subject has the
highest marks?", "What is my average score?"
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StudentNotFoundException, ToolExecutionException
from app.database.db import AsyncSessionLocal
from app.database.models import Marks
from app.tools._shared import ensure_student_exists
from app.models.tool_results import ToolResult


def _grade_label(percentage: float) -> str:
    if percentage >= 90:
        return "A+"
    if percentage >= 80:
        return "A"
    if percentage >= 70:
        return "B"
    if percentage >= 60:
        return "C"
    if percentage >= 50:
        return "D"
    return "Needs Attention"


async def marks_tool(
    student_id: str,
    subject: str | None = None,
    session: AsyncSession | None = None,
) -> "ToolResult":
    """
    Args:
        student_id: e.g. "S001"
        subject: optional, filters to one subject (e.g. "Mathematics").
                 Case-insensitive partial match. If None, returns all subjects.
        session: optional shared AsyncSession (see attendance_tool for the pattern).
    """
    own_session = session is None
    session = session or AsyncSessionLocal()
    try:
        await ensure_student_exists(session, student_id)

        query = select(Marks).where(Marks.student_id == student_id)
        if subject:
            query = query.where(func.lower(Marks.subject).like(f"%{subject.lower()}%"))
        query = query.order_by(Marks.subject, Marks.date)

        result = await session.execute(query)
        rows = result.scalars().all()

        records = [
            {
                "subject": r.subject, "exam_type": r.exam_type,
                "score": r.score, "max_score": r.max_score, "date": r.date,
            }
            for r in rows
        ]

        if not records:
            return ToolResult(
                tool="marks",
                student_id=student_id,
                data={"records": [], "filter": {"subject": subject}},
                summary={
                    "subjects_covered": 0,
                    "overall_average_pct": 0.0,
                    "message": (
                        f"No marks found for subject '{subject}'."
                        if subject
                        else "No marks records found."
                    ),
                },
            )

        by_subject: dict[str, list[dict]] = {}
        for r in records:
            by_subject.setdefault(r["subject"], []).append(r)

        subject_averages = {}
        for subj, recs in by_subject.items():
            total_score = sum(r["score"] for r in recs)
            total_max = sum(r["max_score"] for r in recs)
            pct = round((total_score / total_max) * 100, 1) if total_max else 0.0
            subject_averages[subj] = pct

        overall_avg = (
            round((total_score / total_max) * 100, 1)
            if total_max
            else 0.0
        )
        highest_exam = max(records, key=lambda r: r["score"])
        lowest_exam = min(records, key=lambda r: r["score"])

        strongest = max(subject_averages, key=subject_averages.get)
        weakest = min(subject_averages, key=subject_averages.get)

        return ToolResult(
            tool="marks",
            student_id=student_id,
            data={
                "records": records,
                "filter": {"subject": subject},
                "subject_averages_pct": subject_averages,
            },
            summary={
                "total_exams": len(records),
                "subjects_covered": len(subject_averages),
                "overall_average_pct": overall_avg,
                "overall_grade": _grade_label(overall_avg),

                "strongest_subject": strongest,
                "strongest_subject_pct": subject_averages[strongest],
                
                "weakest_subject": weakest,
                "weakest_subject_pct": subject_averages[weakest],

                "highest_exam_subject": highest_exam["subject"],
                "highest_exam_score": highest_exam["score"],

                "lowest_exam_subject": lowest_exam["subject"],
                "lowest_exam_score": lowest_exam["score"],
            },
        )

    except StudentNotFoundException:
        raise
    except Exception as e:
        raise ToolExecutionException(
            f"Failed to retrieve marks: {str(e)}", tool_name="marks"
        )
    finally:
        if own_session:
            await session.close()