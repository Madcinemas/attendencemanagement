"""
db.py
Database connection and schema setup for the Smart Student Attendance
Management System.

Uses SQLite (file-based, zero-config) as the default SQL engine, matching
the synopsis's note that the exact engine (MySQL or SQLite) would be
finalized before implementation. SQLite was chosen here so the project
runs immediately on any machine with Python, with no server to install.
Swapping to MySQL later only requires changing `get_connection()` and the
parameter placeholder style ('?' -> '%s') in the query modules.
"""

import os
import sqlite3

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DB_PATH = os.path.join(DB_DIR, "attendance.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS admin (
    admin_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS class (
    class_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    class_name    TEXT NOT NULL,
    academic_year TEXT NOT NULL,
    UNIQUE(class_name, academic_year)
);

CREATE TABLE IF NOT EXISTS subject (
    subject_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS teacher (
    teacher_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT UNIQUE,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS student (
    student_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no       TEXT NOT NULL,
    name          TEXT NOT NULL,
    class_id      INTEGER NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1,
    guardian_name TEXT,
    guardian_phone TEXT,
    division      TEXT NOT NULL DEFAULT 'A',
    FOREIGN KEY (class_id) REFERENCES class(class_id),
    UNIQUE(roll_no, class_id)
);

CREATE TABLE IF NOT EXISTS lecture_session (
    session_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_id    INTEGER NOT NULL,
    subject_id    INTEGER NOT NULL,
    class_id      INTEGER NOT NULL,
    division      TEXT NOT NULL DEFAULT '', -- empty means all divisions in the class
    lecture_date  TEXT NOT NULL,   -- 'YYYY-MM-DD'
    start_time    TEXT NOT NULL,   -- 'HH:MM' 24h
    end_time      TEXT NOT NULL,   -- 'HH:MM' 24h
    FOREIGN KEY (teacher_id) REFERENCES teacher(teacher_id),
    FOREIGN KEY (subject_id) REFERENCES subject(subject_id),
    FOREIGN KEY (class_id)   REFERENCES class(class_id)
);

CREATE TABLE IF NOT EXISTS attendance (
    attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    INTEGER NOT NULL,
    student_id    INTEGER NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('Present', 'Absent')),
    submitted_at  TEXT NOT NULL,   -- ISO timestamp, set once on first submit
    updated_at    TEXT,            -- ISO timestamp, set on each correction
    is_locked     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (session_id) REFERENCES lecture_session(session_id),
    FOREIGN KEY (student_id) REFERENCES student(student_id),
    UNIQUE(session_id, student_id)
);
"""


def get_connection():
    """Return a sqlite3 connection with foreign keys enforced."""
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables and apply additive columns without replacing user data."""
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(student)")}
        if "guardian_name" not in columns:
            conn.execute("ALTER TABLE student ADD COLUMN guardian_name TEXT")
        if "guardian_phone" not in columns:
            conn.execute("ALTER TABLE student ADD COLUMN guardian_phone TEXT")
        if "division" not in columns:
            conn.execute("ALTER TABLE student ADD COLUMN division TEXT NOT NULL DEFAULT 'A'")
        session_columns = {row["name"] for row in conn.execute("PRAGMA table_info(lecture_session)")}
        if "division" not in session_columns:
            conn.execute("ALTER TABLE lecture_session ADD COLUMN division TEXT NOT NULL DEFAULT ''")
        conn.commit()
    finally:
        conn.close()


def seed_default_admin():
    """
    Create a default admin account (username: admin / password: admin123)
    the first time the database is created, so the app is usable
    immediately. The password is stored as a salted hash, never plain text.
    """
    from app.auth import hash_password

    conn = get_connection()
    try:
        cur = conn.execute("SELECT COUNT(*) AS c FROM admin")
        if cur.fetchone()["c"] == 0:
            conn.execute(
                "INSERT INTO admin (username, password_hash) VALUES (?, ?)",
                ("admin", hash_password("admin123")),
            )
            conn.commit()
    finally:
        conn.close()
