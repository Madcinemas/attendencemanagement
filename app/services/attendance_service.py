"""
services/attendance_service.py
Attendance Management Module (7.5) + Attendance Modification and
Locking Module (7.6).

Core rule (synopsis 12.2):
    Correction Deadline = Attendance Submission Time + 30 minutes.
A correction is allowed only when:
    1. the logged-in teacher is assigned to the lecture session, AND
    2. the attendance record belongs to that session, AND
    3. the current time is <= the configured deadline.
This is recalculated from `submitted_at` on every request -- never
trusted from a countdown shown only in the UI -- matching the synopsis's
explicit instruction that the rule be enforced in application logic for
every edit, not just the interface.
"""

from datetime import datetime, timedelta
from app.db import get_connection
from app.services.master_data_service import ServiceError
from app.services.session_service import is_teacher_assigned

CORRECTION_WINDOW_MINUTES = 30
_TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def _now_str() -> str:
    return datetime.now().strftime(_TS_FORMAT)


def correction_deadline(submitted_at: str) -> datetime:
    submitted_dt = datetime.strptime(submitted_at, _TS_FORMAT)
    return submitted_dt + timedelta(minutes=CORRECTION_WINDOW_MINUTES)


def submit_attendance(session_id: int, teacher_id: int, statuses: dict):
    """
    statuses: {student_id: 'Present' | 'Absent'}
    Validates teacher assignment, then inserts one row per student with
    the current timestamp as submitted_at. Re-submitting for a student who
    already has a row for this session is treated as a correction and
    routed through the same deadline check as any other edit.
    """
    if not is_teacher_assigned(session_id, teacher_id):
        raise ServiceError("You are not assigned to this lecture session.")
    if not statuses:
        raise ServiceError("No attendance selections were provided.")
    for status in statuses.values():
        if status not in ("Present", "Absent"):
            raise ServiceError("Attendance status must be Present or Absent.")

    conn = get_connection()
    try:
        session = conn.execute(
            "SELECT class_id, division, lecture_date, start_time, end_time "
            "FROM lecture_session WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise ServiceError("Lecture session not found.")
        student_ids = list(statuses)
        if not student_ids:
            raise ServiceError("No active students were selected.")
        placeholders = ",".join("?" for _ in student_ids)
        valid_students = conn.execute(
            f"SELECT student_id FROM student WHERE class_id = ? AND is_active = 1 "
            "AND (? = '' OR division = ?) "
            f"AND student_id IN ({placeholders})",
            [session["class_id"], session["division"], session["division"], *student_ids],
        ).fetchall()
        if len(valid_students) != len(set(student_ids)):
            raise ServiceError("Attendance can only be recorded for active students in this session's class and division.")
        now = _now_str()
        submission_checked = False
        for student_id, status in statuses.items():
            existing = conn.execute(
                "SELECT attendance_id, submitted_at, is_locked FROM attendance "
                "WHERE session_id = ? AND student_id = ?",
                (session_id, student_id),
            ).fetchone()

            if existing is None:
                if not submission_checked:
                    _ensure_session_open(session)
                    submission_checked = True
                conn.execute(
                    "INSERT INTO attendance "
                    "(session_id, student_id, status, submitted_at, is_locked) "
                    "VALUES (?, ?, ?, ?, 0)",
                    (session_id, student_id, status, now),
                )
            else:
                # Duplicate submission for the same student/session (TC09):
                # treat as a correction, subject to the same deadline rule.
                _apply_correction(conn, existing, status, now)
        conn.commit()
    finally:
        conn.close()


def _apply_correction(conn, existing_row, new_status, now_str):
    if existing_row["is_locked"]:
        raise ServiceError("This attendance record is locked and can no longer be edited.")
    deadline = correction_deadline(existing_row["submitted_at"])
    if datetime.now() > deadline:
        conn.execute(
            "UPDATE attendance SET is_locked = 1 WHERE attendance_id = ?",
            (existing_row["attendance_id"],),
        )
        raise ServiceError(
            f"Correction window closed at {deadline.strftime('%H:%M:%S')}. "
            "This record is now locked for teacher editing."
        )
    conn.execute(
        "UPDATE attendance SET status = ?, updated_at = ? WHERE attendance_id = ?",
        (new_status, now_str, existing_row["attendance_id"]),
    )


def correct_attendance(attendance_id: int, teacher_id: int, new_status: str):
    """
    Explicit correction entry point used by the Attendance Correction
    Screen (13.8). Revalidates teacher, session and deadline on every
    request, per 7.6.
    """
    if new_status not in ("Present", "Absent"):
        raise ServiceError("Attendance status must be Present or Absent.")

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT a.attendance_id, a.session_id, a.submitted_at, a.is_locked, "
            "       ls.teacher_id, ls.class_id, ls.division, ls.lecture_date, ls.start_time, ls.end_time, "
            "       s.class_id AS student_class_id, s.division AS student_division, s.is_active AS student_active "
            "FROM attendance a "
            "JOIN lecture_session ls ON ls.session_id = a.session_id "
            "JOIN student s ON s.student_id = a.student_id "
            "WHERE a.attendance_id = ?",
            (attendance_id,),
        ).fetchone()
        if row is None:
            raise ServiceError("Attendance record not found.")
        if row["teacher_id"] != teacher_id:
            raise ServiceError("You are not assigned to this lecture session.")
        if row["student_class_id"] != row["class_id"] or (row["division"] and row["student_division"] != row["division"]):
            raise ServiceError("This attendance record does not belong to the session's class and division.")
        if not row["student_active"]:
            raise ServiceError("This student is inactive and cannot be edited.")
        if row["is_locked"]:
            raise ServiceError("This attendance record is locked and can no longer be edited.")

        deadline = correction_deadline(row["submitted_at"])
        now = datetime.now()
        if now > deadline:
            conn.execute(
                "UPDATE attendance SET is_locked = 1 WHERE attendance_id = ?",
                (attendance_id,),
            )
            conn.commit()
            raise ServiceError(
                f"Correction window closed at {deadline.strftime('%H:%M:%S')}. "
                "This record is now locked for teacher editing."
            )

        conn.execute(
            "UPDATE attendance SET status = ?, updated_at = ? WHERE attendance_id = ?",
            (new_status, now.strftime(_TS_FORMAT), attendance_id),
        )
        conn.commit()
    finally:
        conn.close()


def session_attendance_with_deadline(session_id: int):
    """
    For the Attendance Correction Screen (13.8): returns each student's
    current status plus whether the record is still within its correction
    window, right now.
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT a.attendance_id, a.student_id, s.roll_no, s.name, "
            "       s.guardian_name, s.guardian_phone, "
            "       a.status, a.submitted_at, a.is_locked "
            "FROM attendance a "
            "JOIN student s ON s.student_id = a.student_id "
            "WHERE a.session_id = ? "
            "ORDER BY s.roll_no",
            (session_id,),
        ).fetchall()
    finally:
        conn.close()

    result = []
    now = datetime.now()
    for r in rows:
        deadline = correction_deadline(r["submitted_at"])
        editable = (not r["is_locked"]) and now <= deadline
        result.append({
            "attendance_id": r["attendance_id"],
            "student_id": r["student_id"],
            "roll_no": r["roll_no"],
            "name": r["name"],
            "guardian_name": r["guardian_name"],
            "guardian_phone": r["guardian_phone"],
            "status": r["status"],
            "submitted_at": r["submitted_at"],
            "deadline": deadline.strftime(_TS_FORMAT),
            "editable": editable,
            "seconds_remaining": max(0, int((deadline - now).total_seconds())),
        })
    return result


def sweep_expired_locks():
    """
    Mark any attendance rows whose correction deadline has passed as
    locked. Safe to call on a timer or whenever a relevant screen opens;
    enforcement itself never depends on this having run, since every edit
    path re-checks the deadline independently.
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT attendance_id, submitted_at FROM attendance WHERE is_locked = 0"
        ).fetchall()
        now = datetime.now()
        to_lock = [
            r["attendance_id"] for r in rows
            if now > correction_deadline(r["submitted_at"])
        ]
        if to_lock:
            conn.executemany(
                "UPDATE attendance SET is_locked = 1 WHERE attendance_id = ?",
                [(a,) for a in to_lock],
            )
            conn.commit()
    finally:
        conn.close()


def _ensure_session_open(session):
    """Allow attendance only on the scheduled date and during lecture time."""
    now = datetime.now()
    try:
        lecture_date = datetime.strptime(session["lecture_date"], "%Y-%m-%d").date()
        start = datetime.strptime(session["start_time"], "%H:%M").time()
        end = datetime.strptime(session["end_time"], "%H:%M").time()
    except (ValueError, TypeError):
        raise ServiceError("The lecture session has an invalid date or time.")
    if now.date() != lecture_date or not (start <= now.time() <= end):
        raise ServiceError("Attendance can only be entered during the scheduled lecture time.")
