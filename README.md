# Smart Student Attendance Management System

A responsive browser application for the MCA project synopsis "Smart
Student Attendance Management System": Python's standard-library web
server, a phone-friendly interface, and SQLite storage. The original
Tkinter interface remains available through `run_desktop.py`.

## Quick start

Requires Python 3.8+. No pip packages are required.

```bash
python run.py
```

Open `http://127.0.0.1:8765` in a browser on the same computer. The
current web server listens only on this computer; phone access over Wi-Fi
is not enabled.

On first run, the app creates `data/attendance.db` (SQLite) and seeds a
temporary admin account:

- **Username:** `admin`
- **Password:** `admin123` (must be replaced on first login)

The app requires a new password of at least 12 characters before opening
the admin dashboard. Store that password safely; teacher accounts are
created from the Admin → Teachers tab.

## Project layout

```
attendance_system/
├── run.py                  # Browser app launcher — run this
├── run_desktop.py          # Optional original Tkinter interface
├── requirements.txt
├── data/                   # Created at runtime: attendance.db lives here
├── web/                    # Responsive HTML, CSS and JavaScript interface
└── app/
    ├── main.py              # Tk App class, screen switching
    ├── db.py                # Schema (CREATE TABLE ...) + connection
    ├── auth.py              # PBKDF2 password hashing
    ├── services/            # Business logic (no Tkinter imports)
    │   ├── auth_service.py          # 7.2 Teacher Authentication Module
    │   ├── master_data_service.py   # 7.1 Admin Module, 7.4 Student Mgmt
    │   ├── session_service.py       # 7.3 Lecture Session Management
    │   ├── attendance_service.py    # 7.5 Attendance + 7.6 Correction/Lock
    │   └── report_service.py        # 7.7 Reports Module
    ├── web_server.py        # Browser UI server and JSON API
    └── ui/                  # Original Tkinter screens
        ├── login_frame.py           # 13.1 Login Screen
        ├── admin_frame.py           # 13.2–13.5, 13.9 (admin side)
        └── teacher_frame.py         # 13.6–13.9 (teacher side)
```

Business logic lives entirely in `app/services/`, independent of
Tkinter, as the synopsis's non-functional requirement calls for
("modules should be separated to support testing and future changes").
That's also what made it possible to test the attendance and
correction-window rules headlessly (see Testing below) without needing a
display.

## Implemented, per the synopsis

- **Admin module (7.1):** manage classes, subjects, teachers, students;
  assign lecture sessions.
- **Teacher authentication (7.2):** login, session, logout; passwords
  stored as salted PBKDF2-HMAC-SHA256 hashes, never plain text.
- **Lecture session management (7.3):** each session has a date,
  start/end time, subject, class, optional division and assigned teacher.
  A teacher can only open sessions assigned to them; division-scoped
  sessions show only that division's active students.
- **Student management (7.4):** roll number unique within a class; active
  / inactive status, with division stored on the student. Admins can filter
  the roster by class and division.
- **Attendance entry (7.5):** Present/Absent per student, one row per
  student per session, submission timestamp recorded.
- **Correction & locking (7.6 / 12.2):** `Correction Deadline =
  submitted_at + 30 minutes`. Every edit — not just a UI countdown —
  re-checks the teacher's assignment, the session, and the deadline
  before allowing a change. After the deadline, the record is marked
  locked and further edits are rejected.
- **Reports (7.7 / 12.1):** attendance by student / class / subject /
  date range or month, with class and division filters and
  `Attendance % = Present / Total × 100`. Deactivating a student keeps
  their prior attendance rows for historical reports.
- **Campus login and responsive screens:** uses the supplied campus photo,
  phone-friendly layouts, and tactile button states.
- **One-tap attendance choices:** teachers select Present or Absent with
  separate buttons.
- **Recurring schedules:** admins choose a date range, lecture time, and
  weekdays and optional division; the app creates one session per selected
  day.
- **Separate schedule views:** admin schedule setup is separate from the
  teacher-by-teacher timetable. Teacher dashboards show the current
  month's schedule and today's attendance actions.
- **Parent WhatsApp contact:** opens a parent chat with a prepared message
  after an absence. A teacher or admin reviews it and presses Send; the app
  does not send automatically.

## What's out of scope (per synopsis §6.2)

Automated WhatsApp API delivery, SMS, biometric or QR attendance, a native
mobile APK, and cloud sync remain future enhancements. WhatsApp buttons
open a prefilled chat for a person to send manually. The browser layout
adapts to mobile screens, but the current server is limited to the Windows
computer running it.

## Testing

The synopsis's test strategy (§14) maps onto the `app/services/` layer,
which has no GUI dependency, so you can exercise it directly, e.g.:

```python
from app.services import attendance_service as asvc
# ... create a class/teacher/student/session via master_data_service
# and session_service, then:
asvc.submit_attendance(session_id, teacher_id, {student_id: "Present"})
```

The sample test cases TC01–TC12 from the synopsis correspond to:
`auth_service.login` (TC01–02), `session_service.is_teacher_assigned`
(TC03–04), `attendance_service.submit_attendance` /
`correct_attendance` (TC05–09), `report_service` (TC10), and the
`ServiceError` validation raised throughout the services layer
(TC11–12).

## Notes on the data dictionary (synopsis §12)

The schema in `app/db.py` implements the ADMIN, TEACHER, STUDENT, CLASS,
SUBJECT, LECTURE_SESSION and ATTENDANCE tables from the data dictionary,
including the unique constraint on `(session_id, student_id)` the
synopsis recommends to prevent duplicate attendance rows.
