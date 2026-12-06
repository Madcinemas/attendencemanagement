"""Responsive, local browser interface for the attendance application."""

import json
import os
import secrets
from datetime import date
import threading
import webbrowser
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from app.db import get_connection, init_db, seed_default_admin
from app.services import attendance_service as attendance
from app.services import auth_service, master_data_service as master
from app.services import report_service as reports, session_service as sessions

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
HOST = "127.0.0.1"  # Local only until phone-network access is explicitly approved.
PORT = 8765
TOKENS = {}


class Handler(BaseHTTPRequestHandler):
    server_version = "AttendanceWeb/1.0"

    def log_message(self, fmt, *args):
        print("[attendance] " + fmt % args)

    def send_data(self, status, body, kind="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 1_000_000:
            raise ValueError("Request is too large.")
        value = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object.")
        return value

    def identity(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie.get("attendance_session")
        return TOKENS.get(token.value) if token else None

    def require(self, role=None):
        user = self.identity()
        if not user:
            raise PermissionError("Please sign in again.")
        if user["must_change"]:
            raise PermissionError("Change the seeded administrator password to continue.")
        if role and role != user["role"]:
            raise PermissionError("This action is not available for your account.")
        return user

    def api(self, action):
        try:
            user = self.identity()
            if action == "state":
                return self.send_data(200, {"signed_in": bool(user), "role": user and user["role"],
                    "name": user and user["name"], "must_change": user and user["must_change"]})
            if action == "login":
                data = self.body()
                result = auth_service.login(str(data.get("username", "")).strip(), str(data.get("password", "")))
                if not result.ok:
                    return self.send_data(401, {"error": result.message})
                token = secrets.token_urlsafe(32)
                user = {"role": result.role, "user_id": result.user_id, "name": result.name,
                        "must_change": result.password_change_required}
                TOKENS[token] = user
                return self.send_data(200, {"ok": True}, extra={
                    "Set-Cookie": f"attendance_session={token}; HttpOnly; SameSite=Strict; Path=/"})
            if action == "logout":
                cookie = SimpleCookie(self.headers.get("Cookie", ""))
                token = cookie.get("attendance_session")
                if token:
                    TOKENS.pop(token.value, None)
                return self.send_data(200, {"ok": True}, extra={
                    "Set-Cookie": "attendance_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
            if action == "password":
                if not user or user["role"] != "admin" or not user["must_change"]:
                    raise PermissionError("Password setup is not required for this account.")
                auth_service.change_password("admin", user["user_id"], str(self.body().get("password", "")))
                user["must_change"] = False
                return self.send_data(200, {"ok": True})

            user = self.require()
            if action == "data":
                if user["role"] == "admin":
                    return self.send_data(200, {
                        "classes": [dict(x) for x in master.list_classes()],
                        "subjects": [dict(x) for x in master.list_subjects()],
                        "teachers": [dict(x) for x in master.list_teachers()],
                        "students": [dict(x) for x in master.list_students()],
                        "sessions": [dict(x) for x in sessions.list_sessions()],
                        "report": reports.student_attendance_report(),
                    })
                return self.send_data(200, {"sessions": [dict(x) for x in
                    sessions.list_sessions(teacher_id=user["user_id"]) ]})
            if action == "attendance":
                session_id = int(parse_qs(urlparse(self.path).query).get("session", ["0"])[0])
                if user["role"] != "teacher" or not sessions.is_teacher_assigned(session_id, user["user_id"]):
                    raise PermissionError("You are not assigned to this lecture session.")
                session = sessions.get_session(session_id)
                existing = attendance.session_attendance_with_deadline(session_id)
                rows = existing or [dict(x) for x in sessions.session_students(session_id)]
                return self.send_data(200, {"session": dict(session), "submitted": bool(existing), "students": rows})
            if action == "absences":
                self.require("admin")
                day = parse_qs(urlparse(self.path).query).get("date", [date.today().isoformat()])[0]
                conn = get_connection()
                try:
                    rows = conn.execute(
                        "SELECT s.student_id, s.name, s.roll_no, s.guardian_name, s.guardian_phone, "
                        "c.class_name, ls.lecture_date, sub.subject_name "
                        "FROM attendance a JOIN student s ON s.student_id=a.student_id "
                        "JOIN lecture_session ls ON ls.session_id=a.session_id "
                        "JOIN class c ON c.class_id=ls.class_id "
                        "JOIN subject sub ON sub.subject_id=ls.subject_id "
                        "WHERE a.status='Absent' AND ls.lecture_date=? "
                        "ORDER BY c.class_name, s.roll_no", (day,)).fetchall()
                    return self.send_data(200, [dict(row) for row in rows])
                finally:
                    conn.close()

            data = self.body()
            if action == "password":
                auth_service.change_password(user["role"], user["user_id"], str(data.get("password", "")))
                return self.send_data(200, {"ok": True})
            if action == "attendance-save":
                if user["role"] != "teacher":
                    raise PermissionError("Teacher account required.")
                attendance.submit_attendance(int(data["session_id"]), user["user_id"],
                    {int(key): value for key, value in data["statuses"].items()})
                return self.send_data(200, {"ok": True})
            if action == "correction":
                if user["role"] != "teacher":
                    raise PermissionError("Teacher account required.")
                attendance.correct_attendance(int(data["attendance_id"]), user["user_id"], data["status"])
                return self.send_data(200, {"ok": True})
            if action == "report":
                self.require("admin")
                class_id = data.get("class_id")
                result = reports.student_attendance_report(class_id=int(class_id) if class_id else None,
                    division=data.get("division") or None,
                    date_from=data.get("date_from") or None, date_to=data.get("date_to") or None)
                return self.send_data(200, result)

            self.require("admin")
            if action == "class":
                master.add_class(data.get("class_name", ""), data.get("academic_year", ""))
            elif action == "subject":
                master.add_subject(data.get("subject_name", ""))
            elif action == "teacher":
                master.add_teacher(data.get("name", ""), data.get("email", ""),
                                   data.get("username", ""), data.get("password", ""))
            elif action == "student":
                master.add_student(data.get("roll_no", ""), data.get("name", ""),
                    int(data.get("class_id", 0)), data.get("guardian_name", ""),
                    data.get("guardian_phone", ""), data.get("division", "A"))
            elif action == "student-update":
                master.update_student(int(data["student_id"]), data.get("roll_no", ""),
                    data.get("name", ""), int(data.get("class_id", 0)),
                    data.get("guardian_name", ""), data.get("guardian_phone", ""),
                    data.get("division", "A"))
            elif action == "student-active":
                master.set_student_active(int(data["student_id"]), bool(data["active"]))
            elif action == "teacher-active":
                master.set_teacher_active(int(data["teacher_id"]), bool(data["active"]))
            elif action == "session":
                sessions.add_session(int(data["teacher_id"]), int(data["subject_id"]), int(data["class_id"]),
                    data.get("lecture_date", ""), data.get("start_time", ""), data.get("end_time", ""),
                    data.get("division", ""))
            elif action == "sessions-repeat":
                count = sessions.add_recurring_sessions(int(data["teacher_id"]), int(data["subject_id"]),
                    int(data["class_id"]), data.get("start_date", ""), data.get("end_date", ""),
                    data.get("start_time", ""), data.get("end_time", ""), data.get("weekdays", []),
                    data.get("division", ""))
                return self.send_data(200, {"ok": True, "created": count})
            else:
                return self.send_data(404, {"error": "Unknown action."})
            return self.send_data(200, {"ok": True})
        except PermissionError as error:
            return self.send_data(403, {"error": str(error)})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
            return self.send_data(400, {"error": str(error) or "Invalid request."})
        except master.ServiceError as error:
            return self.send_data(400, {"error": str(error)})
        except Exception as error:
            return self.send_data(500, {"error": str(error) or "Unexpected server error."})

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            return self.api(path.rsplit("/", 1)[-1])
        filename = {"/": "index.html", "/index.html": "index.html",
                    "/styles.css": "styles.css", "/app.js": "app.js",
                    "/assets/university-campus.webp": os.path.join("assets", "university-campus.webp")}.get(path)
        if not filename:
            return self.send_data(404, b"Not found", "text/plain; charset=utf-8")
        try:
            with open(os.path.join(WEB, filename), "rb") as source:
                content = source.read()
            kind = ("image/webp" if filename.endswith(".webp") else
                    "text/html; charset=utf-8" if filename.endswith(".html") else
                    "text/css; charset=utf-8" if filename.endswith(".css") else
                    "text/javascript; charset=utf-8")
            return self.send_data(200, content, kind)
        except OSError:
            return self.send_data(404, b"Web interface files are missing.", "text/plain; charset=utf-8")

    def do_POST(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return self.send_data(404, {"error": "Not found."})
        return self.api(path.rsplit("/", 1)[-1])


def main():
    init_db()
    seed_default_admin()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Attendance app: http://{HOST}:{PORT}")
    print("This version only accepts connections from this computer. Press Ctrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping attendance app...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
