"""
Fees tool.

Handles queries like: "Have I paid this month's fees?", "How much fee is
pending?", "Show payment history."
"""

from datetime import date
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StudentNotFoundException, ToolExecutionException
from app.database.db import AsyncSessionLocal
from app.database.models import Fee
from app.tools._shared import ensure_student_exists
from app.models.tool_results import ToolResult


async def fees_tool(
    student_id: str,
    status: str | None = None,
    session: AsyncSession | None = None,
) -> ToolResult:
    """
    Args:
        student_id: e.g. "S001"
        status: optional filter — "paid" | "pending" | "overdue".
                If None, returns all fee records.
    """
    own_session = session is None
    session = session or AsyncSessionLocal()

    try:
        await ensure_student_exists(session, student_id)

        query = select(Fee).where(Fee.student_id == student_id)

        if status:
            query = query.where(Fee.status == status.lower().strip())

        query = query.order_by(Fee.due_date)

        result = await session.execute(query)
        rows = result.scalars().all()
        
        records = [
            {
                "fee_type": r.fee_type,
                "amount": r.amount,
                "due_date": r.due_date,
                "paid_date": r.paid_date,
                "status": r.status,
            }
            for r in rows
        ]

        if not records:
            return ToolResult(
                tool="fees",
                student_id=student_id,
                data={"records": [], "filter": {"status": status}},
                summary={
                    "total_records": 0,
                    "total_pending_amount": 0.0,
                    "total_overdue_amount": 0.0,
                    "message": (
                        f"No fee records found with status '{status}'."
                        if status
                        else "No fee records found."
                    ),
                },
            )

        today_iso = date.today().isoformat()

        pending_records = [r for r in records if r["status"] == "pending"]
        overdue_records = [r for r in records if r["status"] == "overdue"]
        paid_records = [r for r in records if r["status"] == "paid"]

        total_pending = round(sum(r["amount"] for r in pending_records), 2)
        total_overdue = round(sum(r["amount"] for r in overdue_records), 2)
        total_outstanding = round(total_pending + total_overdue, 2)
        total_paid_ytd = round(sum(r["amount"] for r in paid_records), 2)

        return ToolResult(
            tool="fees",
            student_id=student_id,
            data={
                "records": records,
                "filter": {"status": status},
                "pending_records": pending_records,
                "overdue_records": overdue_records,
            },
            summary={
                "total_records": len(records),
                "paid_count": len(paid_records),
                "pending_count": len(pending_records),
                "overdue_count": len(overdue_records),
                "total_pending_amount": total_pending,
                "total_overdue_amount": total_overdue,
                "total_outstanding_amount": total_outstanding,
                "total_paid_amount": total_paid_ytd,
                "has_outstanding_dues": total_outstanding > 0,
                "checked_on": today_iso,
            },
        )

    except StudentNotFoundException:
        raise

    except Exception as e:
        raise ToolExecutionException(
            f"Failed to retrieve fee records: {str(e)}",
            tool_name="fees",
        )

    finally:
        if own_session:
            await session.close()