"""
Django settings for the Automatic Face Attendance System.

Design note
-----------
All application data lives in MongoDB and is accessed with PyMongo
(see attendance/db.py), so Django's SQL database layer is switched off
(DATABASES = {}).  Login sessions are stored in a signed cookie, which
means no SQL session table is required either.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------
# Core
# --------------------------------------------------------------------------
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-change-me-before-deploying")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "attendance",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,  # finds attendance/templates/attendance/*.html
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------------------------------
# Database: MongoDB (used directly through PyMongo, not the Django ORM)
# --------------------------------------------------------------------------
DATABASES = {}  # no SQL database needed
MONGO_URI = os.environ.get(
    "MONGO_URI",
    "mongodb+srv://sachin:admin123@cluster0.vw3giq8.mongodb.net/?retryWrites=true&w=majority",
)
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "face_attendance")

# --------------------------------------------------------------------------
# Sessions / auth / messages
# --------------------------------------------------------------------------
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_AGE = 60 * 60 * 8          # logged out after 8 hours
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"
LOGIN_URL = "/login/"

# --------------------------------------------------------------------------
# Static / media files
# --------------------------------------------------------------------------
STATIC_URL = "/static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"          # registered student photos go here

# Webcam frames are posted as base64 JPEG strings; allow bigger request bodies.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# --------------------------------------------------------------------------
# Localisation
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = False   # we store plain local date ("YYYY-MM-DD") and time ("HH:MM:SS")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Face recognition tuning
# --------------------------------------------------------------------------
FACE_TOLERANCE = float(os.environ.get("FACE_TOLERANCE", "0.50"))  # lower = stricter (0.6 is dlib default)
FACE_DETECTION_MODEL = os.environ.get("FACE_DETECTION_MODEL", "hog")  # "hog" (CPU) or "cnn" (GPU)
FACE_CACHE_SECONDS = 60          # how long known encodings stay cached in memory
LOW_ATTENDANCE_THRESHOLD = 75.0  # % below which a student is flagged "Shortage" in reports
