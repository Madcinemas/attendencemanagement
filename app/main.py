"""
main.py
Entry point for the Smart Student Attendance Management System.

Run with:  python main.py   (from the project root)
"""

import tkinter as tk
from tkinter import ttk

from app.db import init_db, seed_default_admin
from app.ui.login_frame import LoginFrame
from app.ui.admin_frame import AdminFrame
from app.ui.teacher_frame import TeacherFrame
from app.ui.password_setup_frame import PasswordSetupFrame


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Smart Student Attendance Management System")
        self.geometry("1180x760")
        self.minsize(980, 640)
        self.configure(background="#edf2f7")

        try:
            style = ttk.Style(self)
            if "clam" in style.theme_names():
                style.theme_use("clam")
            style.configure("TFrame", background="#edf2f7")
            style.configure("TLabel", background="#edf2f7", foreground="#1f2937",
                             font=("Segoe UI", 10))
            style.configure("TLabelframe", background="#ffffff", bordercolor="#d7e0ea",
                             relief="ridge", borderwidth=2)
            style.configure("TLabelframe.Label", background="#ffffff", foreground="#17365d",
                             font=("Segoe UI", 10, "bold"))
            style.configure("TButton", padding=(12, 7), font=("Segoe UI", 9, "bold"))
            style.map("TButton", relief=[("pressed", "sunken"), ("active", "raised")],
                      background=[("active", "#dbeafe")])
            style.configure("TNotebook", background="#edf2f7", borderwidth=0)
            style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 9, "bold"))
            style.configure("Treeview", rowheight=28, font=("Segoe UI", 9),
                             background="#ffffff", fieldbackground="#ffffff")
            style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"),
                             background="#dce6f1", foreground="#17365d", padding=7)
        except tk.TclError:
            pass

        init_db()
        seed_default_admin()

        self.current_frame = None
        self._show_login()

    def _clear(self):
        if self.current_frame is not None:
            self.current_frame.destroy()
            self.current_frame = None

    def _show_login(self):
        self._clear()
        self.current_frame = LoginFrame(self, on_success=self._on_login_success)
        self.current_frame.pack(fill="both", expand=True)

    def _on_login_success(self, login_result):
        self._clear()
        if login_result.role == "admin":
            if login_result.password_change_required:
                self.current_frame = PasswordSetupFrame(
                    self, login_result, on_complete=lambda: self._show_admin(login_result)
                )
            else:
                self._show_admin(login_result)
                return
        else:
            self.current_frame = TeacherFrame(self, login_result, on_logout=self._show_login)
        self.current_frame.pack(fill="both", expand=True)

    def _show_admin(self, login_result):
        self._clear()
        self.current_frame = AdminFrame(self, login_result, on_logout=self._show_login)
        self.current_frame.pack(fill="both", expand=True)


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
