"""Additive demo dataset helper. Existing students and staff are preserved."""

import secrets
from app.db import get_connection, init_db
from app.services import master_data_service as master


def seed_demo_data():
    """Ensure 22 demo students and create five demo teacher logins once."""
    init_db()
    conn = get_connection()
    try:
        row = conn.execute("SELECT class_id FROM class ORDER BY class_id LIMIT 1").fetchone()
        class_id = row["class_id"] if row else None
        if class_id is None:
            conn.close()
            class_id = master.add_class("Demo Class", "2026-27")
            conn = get_connection()
        teachers = {r["username"] for r in conn.execute("SELECT username FROM teacher")}
        existing_rolls = {r["roll_no"] for r in conn.execute(
            "SELECT roll_no FROM student WHERE class_id = ?", (class_id,))}
    finally:
        conn.close()

    students = []
    for number in range(1, 23):
        roll = f"DEMO-{number:03d}"
        if roll in existing_rolls:
            conn = get_connection()
            try:
                row = conn.execute(
                    "SELECT student_id, roll_no, name FROM student WHERE class_id = ? AND roll_no = ?",
                    (class_id, roll),
                ).fetchone()
                students.append(dict(row))
            finally:
                conn.close()
            continue
        student_id = master.add_student(roll, f"Demo Student {number:02d}", class_id)
        students.append({"student_id": student_id, "roll_no": roll, "name": f"Demo Student {number:02d}"})

    credentials = []
    if any(f"demo_teacher_{i:02d}" in teachers for i in range(1, 6)):
        raise RuntimeError("Demo teacher accounts already exist; credentials are not reset or replaced.")
    for number in range(1, 6):
        username = f"demo_teacher_{number:02d}"
        password = secrets.token_urlsafe(12)
        teacher_id = master.add_teacher(
            f"Demo Teacher {number:02d}", f"demo.teacher{number:02d}@example.test",
            username, password,
        )
        credentials.append({"teacher_id": teacher_id, "name": f"Demo Teacher {number:02d}",
                            "username": username, "password": password})
    return students, credentials


if __name__ == "__main__":
    student_rows, teacher_logins = seed_demo_data()
    print("Demo students:")
    for student in student_rows:
        print(f"{student['student_id']}\t{student['roll_no']}\t{student['name']}")
    print("\nNew demo teacher credentials (shown once):")
    for teacher in teacher_logins:
        print(f"{teacher['teacher_id']}\t{teacher['username']}\t{teacher['password']}")
