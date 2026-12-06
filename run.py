"""
run.py
Launcher for the Smart Student Attendance Management System.

Usage (from the project root, where this file lives):
    python run.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.web_server import main

if __name__ == "__main__":
    main()
