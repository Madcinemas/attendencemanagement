"""
services/session_service.py
Lecture Session Management Module (synopsis 7.3).

Stores lecture date, start/end time, subject, class and assigned teacher.
Checks whether the logged-in teacher is assigned to a session and whether
the session is within its permitted time window.
"""

from datetime import datetime, date as date_cls, timedelta
from app.db import get_connection
from app.services.master_data_service import ServiceError


def add_session(teacher_id: int, subject_id: int, class_id: int,
                 lecture_date: str, start_time: str, end_time: str,
                 division: str = "") -> int:
    """lecture_date: 'YYYY-MM-DD'; start_time/end_time: 'HH:MM' (24h)."""
    _validate_session_fields(teacher_id, subject_id, class_id, lecture_date, start_time, end_time)
    division = (division or "").strip()
    conn = get_connection()
    try:
        _validate_division(conn, class_id, division)
        cur = conn.execute(
            "INSERT INTO lecture_session "
            "(teacher_id, subject_id, class_id, division, lecture_date, start_time, end_time) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (teacher_id, subject_id, class_id, division, lecture_date, start_time, end_time),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def add_recurring_sessions(teacher_id: int, subject_id: int, class_id: int,
                          start_date: str, end_date: str, start_time: str,
                          end_time: str, weekdays: list,
                          division: str = "") -> int:
    """Create one lecture row for each selected weekday in an inclusive range."""
    _validate_session_fields(teacher_id, subject_id, class_id, start_date, start_time, end_time)
    try:
        first = date_cls.fromisoformat(start_date)
        last = date_cls.fromisoformat(end_date)
        selected = {int(day) for day in weekdays}
    except (TypeError, ValueError):
        raise ServiceError("Choose a valid date range and weekdays.")
    if last < first:
        raise ServiceError("The end date must be on or after the start date.")
    if (last - first).days > 366:
        raise ServiceError("A schedule range cannot be longer than one year.")
    if not selected or not selected.issubset(set(range(7))):
        raise ServiceError("Select at least one lecture day.")

    conn = get_connection()
    try:
        division = (division or "").strip()
        _validate_division(conn, class_id, division)
        created = 0
        current = first
        while current <= last:
            if current.weekday() in selected:
                day = current.isoformat()
                exists = conn.execute(
                    "SELECT 1 FROM lecture_session WHERE teacher_id = ? AND subject_id = ? "
                    "AND class_id = ? AND division = ? AND lecture_date = ? AND start_time = ? AND end_time = ?",
                    (teacher_id, subject_id, class_id, division, day, start_time, end_time),
                ).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO lecture_session "
                        "(teacher_id, subject_id, class_id, division, lecture_date, start_time, end_time) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (teacher_id, subject_id, class_id, division, day, start_time, end_time),
                    )
                    created += 1
            current += timedelta(days=1)
        conn.commit()
        return created
    finally:
        conn.close()


def _validate_session_fields(teacher_id, subject_id, class_id, lecture_date, start_time, end_time):
    if not all([teacher_id, subject_id, class_id, lecture_date, start_time, end_time]):
        raise ServiceError("Teacher, subject, class, date, start time and end time are all required.")
    try:
        datetime.strptime(lecture_date, "%Y-%m-%d")
        t1 = datetime.strptime(start_time, "%H:%M")
        t2 = datetime.strptime(end_time, "%H:%M")
    except ValueError:
        raise ServiceError("Date must be YYYY-MM-DD and times must be HH:MM (24-hour).")
    if t2 <= t1:
        raise ServiceError("End time must be after start time.")


def _validate_division(conn, class_id: int, division: str):
    if not division:
        return
    exists = conn.execute(
        "SELECT 1 FROM student WHERE class_id = ? AND division = ? LIMIT 1",
        (class_id, division),
    ).fetchone()
    if not exists:
        raise ServiceError("Choose a division that has students in the selected class.")


def list_sessions(teacher_id: int = None, lecture_date: str = None):
    conn = get_connection()
    try:
        q = (
            "SELECT ls.session_id, ls.lecture_date, ls.start_time, ls.end_time, ls.division, "
            "       t.name AS teacher_name, sub.subject_name, c.class_name, c.academic_year, "
            "       ls.teacher_id, ls.subject_id, ls.class_id "
            "FROM lecture_session ls "
            "JOIN teacher t ON t.teacher_id = ls.teacher_id "
            "JOIN subject sub ON sub.subject_id = ls.subject_id "
            "JOIN class c ON c.class_id = ls.class_id WHERE 1=1"
        )
        params = []
        if teacher_id:
            q += " AND ls.teacher_id = ?"
            params.append(teacher_id)
        if lecture_date:
            q += " AND ls.lecture_date = ?"
            params.append(lecture_date)
        q += " ORDER BY ls.lecture_date DESC, ls.start_time"
        return conn.execute(q, params).fetchall()
    finally:
        conn.close()


def get_session(session_id: int):
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT ls.*, t.name AS teacher_name, sub.subject_name, c.class_name "
            "FROM lecture_session ls "
            "JOIN teacher t ON t.teacher_id = ls.teacher_id "
            "JOIN subject sub ON sub.subject_id = ls.subject_id "
            "JOIN class c ON c.class_id = ls.class_id "
            "WHERE ls.session_id = ?",
            (session_id,),
        ).fetchone()
    finally:
        conn.close()


def is_teacher_assigned(session_id: int, teacher_id: int) -> bool:
    """Prevent access to another teacher's session (7.3)."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT ls.teacher_id FROM lecture_session ls "
            "JOIN teacher t ON t.teacher_id = ls.teacher_id "
            "WHERE ls.session_id = ? AND t.is_active = 1",
            (session_id,),
        ).fetchone()
        return bool(row) and row["teacher_id"] == teacher_id
    finally:
        conn.close()


def session_students(session_id: int):
    """Class-wise student list for the session's class (7.4)."""
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT s.student_id, s.roll_no, s.name, s.guardian_name, s.guardian_phone "
            "FROM student s "
            "JOIN lecture_session ls ON ls.class_id = s.class_id "
            "WHERE ls.session_id = ? AND s.is_active = 1 "
            "AND (ls.division = '' OR s.division = ls.division) "
            "ORDER BY s.roll_no",
            (session_id,),
        ).fetchall()
    finally:
        conn.close()
