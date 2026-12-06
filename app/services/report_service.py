"""
services/report_service.py
Reports Module (synopsis 7.7).

Attendance Percentage Formula (12.1):
    Attendance % = (Present Sessions / Total Conducted Sessions) * 100
"""

from app.db import get_connection


def student_attendance_report(student_id: int = None, class_id: int = None,
                               subject_id: int = None, date_from: str = None,
                               date_to: str = None, division: str = None):
    """
    Attendance by student, class, subject, or date range (13.9).
    Returns one row per student with present/absent/total counts and
    percentage.
    """
    conn = get_connection()
    try:
        q = (
            "SELECT s.student_id, s.roll_no, s.name, s.division, c.class_name, "
            "       SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_count, "
            "       SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent_count, "
            "       COUNT(a.attendance_id) AS total_count "
            "FROM student s "
            "JOIN class c ON c.class_id = s.class_id "
            "LEFT JOIN attendance a ON a.student_id = s.student_id "
            "LEFT JOIN lecture_session ls ON ls.session_id = a.session_id "
            "WHERE 1=1"
        )
        params = []
        if student_id:
            q += " AND s.student_id = ?"
            params.append(student_id)
        if class_id:
            q += " AND s.class_id = ?"
            params.append(class_id)
        if division:
            q += " AND s.division = ?"
            params.append(division)
        if subject_id:
            q += " AND ls.subject_id = ?"
            params.append(subject_id)
        if date_from:
            q += " AND (ls.lecture_date IS NULL OR ls.lecture_date >= ?)"
            params.append(date_from)
        if date_to:
            q += " AND (ls.lecture_date IS NULL OR ls.lecture_date <= ?)"
            params.append(date_to)
        q += " GROUP BY s.student_id ORDER BY c.class_name, s.roll_no"

        rows = conn.execute(q, params).fetchall()
    finally:
        conn.close()

    report = []
    for r in rows:
        total = r["total_count"] or 0
        present = r["present_count"] or 0
        pct = round((present / total) * 100, 2) if total > 0 else 0.0
        report.append({
            "student_id": r["student_id"],
            "roll_no": r["roll_no"],
            "name": r["name"],
            "class_name": r["class_name"],
            "division": r["division"],
            "present": present,
            "absent": r["absent_count"] or 0,
            "total": total,
            "percentage": pct,
        })
    return report


def session_wise_report(session_id: int):
    """Session-wise attendance view (13.9)."""
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT s.roll_no, s.name, a.status, a.submitted_at, a.is_locked "
            "FROM attendance a "
            "JOIN student s ON s.student_id = a.student_id "
            "WHERE a.session_id = ? "
            "ORDER BY s.roll_no",
            (session_id,),
        ).fetchall()
    finally:
        conn.close()
