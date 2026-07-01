"""
Shared helpers for tool implementations.
Kept private (leading underscore) since this is internal to app/tools/ —
not part of the public tool interface that the ToolRouter calls.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StudentNotFoundException
from app.database.models import Student


async def ensure_student_exists(session: AsyncSession, student_id: str) -> Student:
    """Raises StudentNotFoundException if student_id has no matching record.
    Returns the Student row on success (callers often need class_name/section too).
    """
    result = await session.execute(select(Student).where(Student.id == student_id))
    student = result.scalar_one_or_none()
    if student is None:
        raise StudentNotFoundException(student_id)
    return student