"""
services/auth_service.py
Teacher Authentication Module + Admin login (synopsis section 7.2).
"""

from app.db import get_connection
from app.auth import verify_password, hash_password


class LoginResult:
    def __init__(self, ok, role=None, user_id=None, name=None, message="",
                 password_change_required=False):
        self.ok = ok
        self.role = role          # 'admin' or 'teacher'
        self.user_id = user_id
        self.name = name
        self.message = message
        self.password_change_required = password_change_required


def login(username: str, password: str) -> LoginResult:
    """
    Verify credentials against stored admin and teacher account data.
    Tries admin first, then teacher. Rejects invalid credentials and
    inactive teacher accounts.
    """
    if not username or not password:
        return LoginResult(False, message="Username and password are required.")

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT admin_id, username, password_hash FROM admin WHERE username = ?",
            (username,),
        ).fetchone()
        if row and verify_password(password, row["password_hash"]):
            must_change = verify_password("admin123", row["password_hash"])
            return LoginResult(True, role="admin", user_id=row["admin_id"],
                               name=row["username"], password_change_required=must_change)

        row = conn.execute(
            "SELECT teacher_id, name, password_hash, is_active FROM teacher WHERE username = ?",
            (username,),
        ).fetchone()
        if row:
            if not row["is_active"]:
                return LoginResult(False, message="This teacher account is deactivated.")
            if verify_password(password, row["password_hash"]):
                return LoginResult(True, role="teacher", user_id=row["teacher_id"], name=row["name"])

        return LoginResult(False, message="Invalid username or password.")
    finally:
        conn.close()


def change_password(role: str, user_id: int, new_password: str):
    if role not in ("admin", "teacher"):
        raise ValueError("Unknown account role.")
    if len(new_password) < 12:
        raise ValueError("Use a password with at least 12 characters.")
    conn = get_connection()
    try:
        table = "admin" if role == "admin" else "teacher"
        id_col = "admin_id" if role == "admin" else "teacher_id"
        conn.execute(
            f"UPDATE {table} SET password_hash = ? WHERE {id_col} = ?",
            (hash_password(new_password), user_id),
        )
        conn.commit()
    finally:
        conn.close()
