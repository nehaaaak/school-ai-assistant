"""
Database seed script.

Creates all tables from the SQLAlchemy models (app/database/models.py) and
populates them with realistic data for one demo student, S001 (Aarav
Sharma, Class 10-A).

Data is deliberately varied, not uniform, so every tool produces
non-trivial output during the demo:
  - Attendance hovers around 87-90% — good enough to be "fine" but low
    enough that "can I reach 90%?" (attendance insight) is a real
    calculation.
  - Marks: strong in Math & Computer Science, weak in Chemistry — gives
    recommendations and study-planner features something real to act on.
  - Fees: a mix of paid / pending / overdue.
  - Homework: pending due tomorrow, pending due in 3 days, one overdue,
    a few already submitted.
  - Timetable: a full Mon–Fri week for class 10-A.

Run with:  python -m mock_data.seed_db
"""

import asyncio
import sys
from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logger import logger
from app.database.db import AsyncSessionLocal, Base, engine
from app.database.models import (
    Attendance,
    Conversation,
    Episode,
    Fee,
    Homework,
    Marks,
    Message,
    Student,
    Timetable,
)

_settings = get_settings()

STUDENT_ID = "S001"
CLASS_NAME = "10"
SECTION = "A"

SUBJECTS = ["Mathematics", "Science", "Chemistry", "English", "History", "Computer Science"]



def _today() -> date:
    return date.today()


def _iso(d: date) -> str:
    return d.isoformat()



# Data builders — each returns a list of tuples ready for executemany
def build_student() -> tuple:
    return (STUDENT_ID, "Aarav Sharma", CLASS_NAME, SECTION, "priya.sharma@example.com", "Priya Sharma")


def build_attendance() -> list[tuple]:
    """
    ~90 school days (roughly last 4 months, weekdays only), one row per
    subject per day attended, targeting ~87% present rate with a mix of
    absent/late so attendance insights have real numbers to work with.
    """
    rows = []
    today = _today()
    day = today - timedelta(days=130)  # walk back ~130 calendar days to get ~90 weekdays
    attendance_cycle = (
        ["present"] * 7 + ["late"] + ["present"] * 6 + ["absent"] + ["present"] * 5
    )  # ~87% present, rest late/absent — repeats
    cycle_idx = 0

    while day <= today:
        if day.weekday() < 5:  # Monday(0)..Friday(4)
            status = attendance_cycle[cycle_idx % len(attendance_cycle)]
            cycle_idx += 1
            # one attendance row per day (whole-day status), subject set to "General"
            # for simplicity — individual tools aggregate as needed
            rows.append((STUDENT_ID, _iso(day), status, "General"))
        day += timedelta(days=1)

    return rows


def build_marks() -> list[tuple]:
    """
    Two exam cycles (unit_test, midterm) across all subjects, scores
    deliberately varied per subject to create clear strong/weak patterns.
    """
    # (subject, unit_test_score, midterm_score) out of 100
    subject_profile = {
        "Mathematics":        (88, 92),
        "Computer Science":   (85, 90),
        "Science":            (74, 78),
        "English":            (70, 73),
        "History":            (68, 65),
        "Chemistry":          (52, 58),
    }
    rows = []
    today = _today()
    unit_test_date = today - timedelta(days=70)
    midterm_date = today - timedelta(days=25)

    for subject, (ut_score, mid_score) in subject_profile.items():
        rows.append((STUDENT_ID, subject, "unit_test", ut_score, 100, _iso(unit_test_date)))
        rows.append((STUDENT_ID, subject, "midterm", mid_score, 100, _iso(midterm_date)))

    return rows


def build_fees() -> list[tuple]:
    """Four months: two paid, one pending (due soon), one overdue (past due)."""
    today = _today()
    rows = [
        (STUDENT_ID, "Tuition - 3 months ago", 15000, _iso(today - timedelta(days=95)),
         _iso(today - timedelta(days=98)), "paid"),
        (STUDENT_ID, "Tuition - 2 months ago", 15000, _iso(today - timedelta(days=65)),
         _iso(today - timedelta(days=67)), "paid"),
        (STUDENT_ID, "Tuition - last month", 15000, _iso(today - timedelta(days=20)),
         None, "overdue"),
        (STUDENT_ID, "Tuition - this month", 15000, _iso(today + timedelta(days=10)),
         None, "pending"),
    ]
    return rows


def build_homework() -> list[tuple]:
    today = _today()
    rows = [
        (STUDENT_ID, "Chemistry", "Balance 10 chemical equations (Ch. 4)",
         _iso(today - timedelta(days=2)), _iso(today + timedelta(days=1)), "pending"),
        (STUDENT_ID, "Mathematics", "Complete exercise 7.3 — Trigonometric identities",
         _iso(today - timedelta(days=1)), _iso(today + timedelta(days=3)), "pending"),
        (STUDENT_ID, "History", "Write a 500-word essay on the Industrial Revolution",
         _iso(today - timedelta(days=6)), _iso(today - timedelta(days=1)), "overdue"),
        (STUDENT_ID, "English", "Read Chapter 5 and answer comprehension questions",
         _iso(today - timedelta(days=10)), _iso(today - timedelta(days=5)), "submitted"),
        (STUDENT_ID, "Science", "Lab report — photosynthesis experiment",
         _iso(today - timedelta(days=12)), _iso(today - timedelta(days=7)), "submitted"),
        (STUDENT_ID, "Computer Science", "Implement a basic calculator in Python",
         _iso(today - timedelta(days=8)), _iso(today - timedelta(days=2)), "submitted"),
    ]
    return rows


def build_timetable() -> list[tuple]:
    """Full Mon–Fri timetable, 6 periods/day, class 10-A."""
    periods = [
        ("09:00", "09:45"), ("09:45", "10:30"), ("10:45", "11:30"),
        ("11:30", "12:15"), ("13:00", "13:45"), ("13:45", "14:30"),
    ]
    teachers = {
        "Mathematics": "Mr. Verma",
        "Science": "Mrs. Iyer",
        "Chemistry": "Mr. Khan",
        "English": "Ms. D'Souza",
        "History": "Mrs. Nair",
        "Computer Science": "Mr. Rao",
    }
    # Weekly subject rotation — different order each day, each subject ~5x/week
    weekly_plan = {
        "Monday":    ["Mathematics", "Science", "English", "Chemistry", "History", "Computer Science"],
        "Tuesday":   ["Chemistry", "Mathematics", "Computer Science", "English", "Science", "History"],
        "Wednesday": ["Science", "History", "Mathematics", "Computer Science", "Chemistry", "English"],
        "Thursday":  ["English", "Chemistry", "History", "Mathematics", "Computer Science", "Science"],
        "Friday":    ["Computer Science", "English", "Science", "History", "Mathematics", "Chemistry"],
    }

    rows = []
    for day_name, subjects_for_day in weekly_plan.items():
        for (start, end), subject in zip(periods, subjects_for_day):
            rows.append((
                CLASS_NAME, SECTION, subject, teachers[subject],
                day_name, start, end, f"Room {101 + SUBJECTS.index(subject)}"
            ))
    return rows



# Seeding logic
async def _create_schema() -> None:
    """Creates all tables from the ORM models if they don't already exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def _clear_existing_data(session: AsyncSession) -> None:
    """Idempotent re-seeding — safe to run seed_db.py multiple times.

    Order matters: children before parents, to respect foreign keys.
    """
    for model in [Message, Conversation, Episode, Attendance, Marks, Fee, Homework, Timetable, Student]:
        await session.execute(delete(model))
    await session.commit()


async def seed() -> None:
    await _create_schema()

    async with AsyncSessionLocal() as session:
        try:
            await _clear_existing_data(session)

            student_id, name, class_name, section, parent_email, parent_name = build_student()
            session.add(Student(
                id=student_id, name=name, class_name=class_name, section=section,
                parent_email=parent_email, parent_name=parent_name,
            ))

            attendance_rows = build_attendance()
            session.add_all([
                Attendance(student_id=r[0], date=r[1], status=r[2], subject=r[3])
                for r in attendance_rows
            ])

            marks_rows = build_marks()
            session.add_all([
                Marks(student_id=r[0], subject=r[1], exam_type=r[2], score=r[3], max_score=r[4], date=r[5])
                for r in marks_rows
            ])

            fees_rows = build_fees()
            session.add_all([
                Fee(student_id=r[0], fee_type=r[1], amount=r[2], due_date=r[3], paid_date=r[4], status=r[5])
                for r in fees_rows
            ])

            homework_rows = build_homework()
            session.add_all([
                Homework(
                    student_id=r[0], subject=r[1], description=r[2],
                    assigned_date=r[3], due_date=r[4], status=r[5],
                )
                for r in homework_rows
            ])

            timetable_rows = build_timetable()
            session.add_all([
                Timetable(
                    class_name=r[0], section=r[1], subject=r[2], teacher=r[3],
                    day_of_week=r[4], start_time=r[5], end_time=r[6], room=r[7],
                )
                for r in timetable_rows
            ])

            await session.commit()

            present_count = sum(1 for r in attendance_rows if r[2] == "present")
            attendance_pct = round(100 * present_count / len(attendance_rows), 1)

            logger.info(
                "Database seeded successfully",
                extra={
                    "db_path": _settings.sqlite_path,
                    "students": 1,
                    "attendance_rows": len(attendance_rows),
                    "attendance_pct": attendance_pct,
                    "marks_rows": len(marks_rows),
                    "fees_rows": len(fees_rows),
                    "homework_rows": len(homework_rows),
                    "timetable_rows": len(timetable_rows),
                },
            )
            print(f"✓ Seeded database at {_settings.sqlite_path}")
            print(f"  Student: {STUDENT_ID} — Aarav Sharma, Class {CLASS_NAME}-{SECTION}")
            print(f"  Attendance: {len(attendance_rows)} days ({attendance_pct}% present)")
            print(f"  Marks: {len(marks_rows)} records across {len(SUBJECTS)} subjects")
            print(f"  Fees: {len(fees_rows)} records")
            print(f"  Homework: {len(homework_rows)} records")
            print(f"  Timetable: {len(timetable_rows)} periods/week")

        except Exception as e:
            await session.rollback()
            logger.error("Database seeding failed", extra={"error": str(e)})
            print(f"✗ Seeding failed: {e}", file=sys.stderr)
            raise


if __name__ == "__main__":
    asyncio.run(seed())