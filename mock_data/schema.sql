-- School ERP Assistant — Database Schema

-- ERP DOMAIN TABLES
CREATE TABLE IF NOT EXISTS students (
    id              TEXT PRIMARY KEY,           -- e.g. "S001"
    name            TEXT NOT NULL,
    class_name      TEXT NOT NULL,              -- e.g. "10"
    section         TEXT NOT NULL,              -- e.g. "A"
    parent_email    TEXT,
    parent_name     TEXT
);

CREATE TABLE IF NOT EXISTS attendance (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      TEXT NOT NULL REFERENCES students(id),
    date            TEXT NOT NULL,              -- ISO date "YYYY-MM-DD"
    status          TEXT NOT NULL CHECK (status IN ('present', 'absent', 'late')),
    subject         TEXT NOT NULL                -- attendance is taken per-period
);

CREATE TABLE IF NOT EXISTS marks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      TEXT NOT NULL REFERENCES students(id),
    subject         TEXT NOT NULL,
    exam_type       TEXT NOT NULL CHECK (exam_type IN ('unit_test', 'midterm', 'final')),
    score           REAL NOT NULL,
    max_score       REAL NOT NULL,
    date            TEXT NOT NULL                -- ISO date
);

CREATE TABLE IF NOT EXISTS fees (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      TEXT NOT NULL REFERENCES students(id),
    fee_type        TEXT NOT NULL,               -- e.g. "Tuition - June"
    amount          REAL NOT NULL,
    due_date        TEXT NOT NULL,               -- ISO date
    paid_date       TEXT,                        -- ISO date, NULL if unpaid
    status          TEXT NOT NULL CHECK (status IN ('paid', 'pending', 'overdue'))
);

CREATE TABLE IF NOT EXISTS homework (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      TEXT NOT NULL REFERENCES students(id),
    subject         TEXT NOT NULL,
    description     TEXT NOT NULL,
    assigned_date   TEXT NOT NULL,               -- ISO date
    due_date        TEXT NOT NULL,               -- ISO date
    status          TEXT NOT NULL CHECK (status IN ('pending', 'submitted', 'overdue'))
);

CREATE TABLE IF NOT EXISTS timetable (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    class_name      TEXT NOT NULL,
    section         TEXT NOT NULL,
    subject         TEXT NOT NULL,
    teacher         TEXT NOT NULL,
    day_of_week     TEXT NOT NULL CHECK (
                        day_of_week IN ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday')
                    ),
    start_time      TEXT NOT NULL,               -- "HH:MM" 24hr
    end_time        TEXT NOT NULL,
    room            TEXT
);