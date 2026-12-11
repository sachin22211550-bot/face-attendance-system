"""Small business-logic helpers shared by views and management commands."""
from datetime import datetime

from django.contrib.auth.hashers import make_password
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .db import attendance, now_time_str, today_str, users


def create_user(username, password, role="teacher", name=""):
    """Insert a new admin/teacher. Raises ValueError if the username is taken."""
    if role not in ("admin", "teacher"):
        raise ValueError("role must be 'admin' or 'teacher'")
    try:
        users().insert_one(
            {
                "username": username,
                "password_hash": make_password(password),  # PBKDF2 by default
                "role": role,
                "name": name or username,
                "created_at": datetime.now(),
            }
        )
    except DuplicateKeyError:
        raise ValueError(f"User '{username}' already exists.")


def mark_attendance(student):
    """
    Mark `student` present for today -- at most once per day.

    Uses a single atomic upsert (find_one_and_update with $setOnInsert), so
    concurrent requests can never create duplicates.

    Returns (newly_marked: bool, time_str: str)
    """
    date = today_str()
    time_str = now_time_str()
    doc = {
        "roll_no": student["roll_no"],
        "student_name": student["name"],
        "class_name": student["class_name"],
        "date": date,
        "time": time_str,
        "status": "Present",
    }
    try:
        existing = attendance().find_one_and_update(
            {"roll_no": student["roll_no"], "date": date},
            {"$setOnInsert": doc},
            upsert=True,
            return_document=ReturnDocument.BEFORE,  # None  => we just inserted it
        )
    except DuplicateKeyError:  # extremely rare race between two upserts
        existing = attendance().find_one({"roll_no": student["roll_no"], "date": date})
    if existing is None:
        return True, time_str
    return False, existing["time"]
