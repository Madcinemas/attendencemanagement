"""
services/master_data_service.py
Admin Module (7.1): classes, subjects, students, teachers.
Student Management Module (7.4).
"""

import sqlite3
from app.db import get_connection
from app.auth import hash_password


class ServiceError(Exception):
    """Raised for validation / constraint errors surfaced to the UI."""
    pass


# ---------------------------------------------------------------- Class ---

def add_class(class_name: str, academic_year: str) -> int:
    if not class_name.strip() or not academic_year.strip():
        raise ServiceError("Class name and academic year are required.")
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO class (class_name, academic_year) VALUES (?, ?)",
            (class_name.strip(), academic_year.strip()),
        )
        conn.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ServiceError("This class/academic-year combination already exists.")
    finally:
        conn.close()


def list_classes():
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT class_id, class_name, academic_year FROM class ORDER BY class_name"
        ).fetchall()
    finally:
        conn.close()


def delete_class(class_id: int):
    conn = get_connection()
    try:
        in_use = conn.execute(
            "SELECT COUNT(*) AS c FROM student WHERE class_id = ?", (class_id,)
        ).fetchone()["c"]
        if in_use:
            raise ServiceError("Cannot delete a class that still has students assigned.")
        conn.execute("DELETE FROM class WHERE class_id = ?", (class_id,))
        conn.commit()
    finally:
        conn.close()


# -------------------------------------------------------------- Subject ---

def add_subject(subject_name: str) -> int:
    if not subject_name.strip():
        raise ServiceError("Subject name is required.")
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO subject (subject_name) VALUES (?)", (subject_name.strip(),)
        )
        conn.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ServiceError("This subject already exists.")
    finally:
        conn.close()


def list_subjects():
    conn = get_connection()
    try:
        return conn.execute(
            "SELECT subject_id, subject_name FROM subject ORDER BY subject_name"
        ).fetchall()
    finally:
        conn.close()


def delete_subject(subject_id: int):
    conn = get_connection()
    try:
        in_use = conn.execute(
            "SELECT COUNT(*) AS c FROM lecture_session WHERE subject_id = ?", (subject_id,)
        ).fetchone()["c"]
        if in_use:
            raise ServiceError("Cannot delete a subject used in lecture sessions.")
        conn.execute("DELETE FROM subject WHERE subject_id = ?", (subject_id,))
        conn.commit()
    finally:
        conn.close()


# -------------------------------------------------------------- Teacher ---

def add_teacher(name: str, email: str, username: str, password: str) -> int:
    if not name.strip() or not username.strip() or not password:
        raise ServiceError("Name, username and password are required.")
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO teacher (name, email, username, password_hash, is_active) "
            "VALUES (?, ?, ?, ?, 1)",
            (name.strip(), email.strip() or None, username.strip(), hash_password(password)),
        )
        conn.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ServiceError("Username or email already in use.")
    finally:
        conn.close()


def list_teachers(active_only: bool = False):
    conn = get_connection()
    try:
        q = "SELECT teacher_id, name, email, username, is_active FROM teacher"
        if active_only:
            q += " WHERE is_active = 1"
        q += " ORDER BY name"
        return conn.execute(q).fetchall()
    finally:
        conn.close()


def set_teacher_active(teacher_id: int, is_active: bool):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE teacher SET is_active = ? WHERE teacher_id = ?",
            (1 if is_active else 0, teacher_id),
        )
        conn.commit()
    finally:
        conn.close()


# -------------------------------------------------------------- Student ---

def add_student(roll_no: str, name: str, class_id: int,
               guardian_name: str = "", guardian_phone: str = "",
               division: str = "A") -> int:
    if not roll_no.strip() or not name.strip() or not class_id:
        raise ServiceError("Roll number, name and class are required.")
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO student (roll_no, name, class_id, is_active, guardian_name, guardian_phone, division) "
            "VALUES (?, ?, ?, 1, ?, ?, ?)",
            (roll_no.strip(), name.strip(), class_id, guardian_name.strip() or None,
             guardian_phone.strip() or None, division.strip() or "A"),
        )
        conn.commit()
        return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ServiceError("This roll number already exists in the selected class.")
    finally:
        conn.close()


def update_student(student_id: int, roll_no: str, name: str, class_id: int,
                   guardian_name: str = "", guardian_phone: str = "",
                   division: str = "A"):
    if not roll_no.strip() or not name.strip() or not class_id:
        raise ServiceError("Roll number, name and class are required.")
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE student SET roll_no = ?, name = ?, class_id = ?, guardian_name = ?, "
            "guardian_phone = ?, division = ? WHERE student_id = ?",
            (roll_no.strip(), name.strip(), class_id, guardian_name.strip() or None,
             guardian_phone.strip() or None, division.strip() or "A", student_id),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise ServiceError("This roll number already exists in the selected class.")
    finally:
        conn.close()


def list_students(class_id: int = None, search: str = None, division: str = None):
    conn = get_connection()
    try:
        q = (
            "SELECT s.student_id, s.roll_no, s.name, s.class_id, s.is_active, "
            "       s.guardian_name, s.guardian_phone, s.division, "
            "       c.class_name, c.academic_year "
            "FROM student s JOIN class c ON c.class_id = s.class_id WHERE 1=1"
        )
        params = []
        if class_id:
            q += " AND s.class_id = ?"
            params.append(class_id)
        if division:
            q += " AND s.division = ?"
            params.append(division)
        if search:
            q += " AND (s.name LIKE ? OR s.roll_no LIKE ?)"
            like = f"%{search}%"
            params += [like, like]
        q += " ORDER BY c.class_name, s.roll_no"
        return conn.execute(q, params).fetchall()
    finally:
        conn.close()


def set_student_active(student_id: int, is_active: bool):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE student SET is_active = ? WHERE student_id = ?",
            (1 if is_active else 0, student_id),
        )
        conn.commit()
    finally:
        conn.close()
