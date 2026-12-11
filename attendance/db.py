"""
MongoDB helper utilities.

Collections
-----------
users       : username, password_hash, role ("admin" | "teacher"), name
students    : roll_no, name, class_name, email, face_encoding (128 floats), image_path
attendance  : roll_no, student_name, class_name, date ("YYYY-MM-DD"),
              time ("HH:MM:SS"), status

A single MongoClient is shared by the whole process (PyMongo clients are
thread-safe and manage their own connection pool).
"""
import threading
from datetime import datetime

from django.conf import settings
from pymongo import ASCENDING, MongoClient

_client = None
_indexes_ready = False
_lock = threading.Lock()


def get_db():
    """Return the application database, creating the client/indexes on first use."""
    global _client, _indexes_ready
    with _lock:
        if _client is None:
            _client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=5000)
        db = _client[settings.MONGO_DB_NAME]
        if not _indexes_ready:
            _create_indexes(db)
            _indexes_ready = True
    return db


def _create_indexes(db):
    db.users.create_index("username", unique=True)
    db.students.create_index("roll_no", unique=True)
    # One attendance record per student per day -> duplicates are impossible,
    # even if two browser tabs / frames mark the same student simultaneously.
    db.attendance.create_index([("roll_no", ASCENDING), ("date", ASCENDING)], unique=True)
    db.attendance.create_index("date")
    db.attendance.create_index("class_name")


def users():
    return get_db()["users"]


def students():
    return get_db()["students"]


def attendance():
    return get_db()["attendance"]


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


def now_time_str():
    return datetime.now().strftime("%H:%M:%S")


def distinct_classes():
    """Sorted list of class names that have at least one registered student."""
    return sorted(c for c in students().distinct("class_name") if c)
