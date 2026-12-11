# Automatic Face Attendance System

Django + MongoDB + OpenCV + `face_recognition` (dlib). Teachers/admins log in, register students
with a webcam photo, run live face-based attendance in the browser, and export reports to CSV / Excel.

## Folder structure

```
face_attendance_system/
├── manage.py
├── requirements.txt
├── README.md
├── config/
│   ├── settings.py            # Mongo URI, face tolerance, session/auth config
│   ├── urls.py
│   └── wsgi.py
├── attendance/
│   ├── apps.py
│   ├── db.py                  # MongoDB client, collections, indexes
│   ├── services.py            # create_user(), mark_attendance() (atomic, once per day)
│   ├── decorators.py          # login_required / admin_required (session based)
│   ├── face_utils.py          # decode image, encode face, cache encodings, match, recognise
│   ├── reports.py             # daily / monthly / student-wise reports + CSV / XLSX export
│   ├── views.py               # all 5 modules
│   ├── urls.py
│   ├── management/commands/
│   │   ├── create_admin.py    # default admin  (admin / admin123)
│   │   └── create_user.py     # add more teachers / admins
│   ├── templates/attendance/
│   │   ├── base.html  login.html  dashboard.html  register_student.html
│   │   ├── students.html  live_attendance.html  records.html  reports.html
│   └── static/attendance/
│       ├── css/style.css
│       └── js/webcam_capture.js   live_attendance.js
└── media/students/            # registered face photos (created automatically)
```

## Setup (Windows 10/11)

1. **Install Python 3.10 or 3.11** (64-bit) and tick "Add Python to PATH".
2. **Install MongoDB Community Server** from mongodb.com (choose "Install as a Service").
   Check it runs: open *Services* -> "MongoDB Server" -> Running. Default URI: `mongodb://localhost:27017`.
   (Optional) install MongoDB Compass to browse the `face_attendance` database.
3. **Create a virtual environment**
   ```
   cd face_attendance_system
   python -m venv venv
   venv\Scripts\activate
   ```
4. **Install dlib first** (see tips below), then everything else:
   ```
   pip install -r requirements.txt
   ```
5. **(Optional) configure** with environment variables (PowerShell example):
   ```
   $env:MONGO_URI = "mongodb://localhost:27017"
   $env:MONGO_DB_NAME = "face_attendance"
   $env:DJANGO_SECRET_KEY = "put-a-long-random-string-here"
   ```
   MongoDB Atlas works too: `mongodb+srv://user:pass@cluster.mongodb.net`.
6. **Create the default admin**: `python manage.py create_admin` -> user `admin`, password `admin123`
   (change it!). More users: `python manage.py create_user priya --name "Prof. Priya" --role teacher`
7. **Run**: `python manage.py runserver` and open **http://localhost:8000**
   (use `localhost`, not your LAN IP - browsers only allow camera access on localhost or HTTPS).

## Windows dlib installation tips

`face_recognition` needs `dlib`, which must be compiled on Windows unless you use a wheel.

* **Easiest - pre-built wheel:**
  ```
  pip install dlib-bin
  pip install face_recognition --no-deps
  pip install face_recognition_models Click Pillow "setuptools<81"
  ```
  then `pip install -r requirements.txt` for the rest (face_recognition is already satisfied).
* **Build from source (if the wheel is unavailable for your Python version):**
  1. Install *Visual Studio Build Tools* -> workload **"Desktop development with C++"**.
  2. `pip install cmake`
  3. `pip install dlib` (takes 5-15 minutes), then `pip install face_recognition`.
* Use 64-bit Python 3.10/3.11. If `face_recognition_models` complains about `pkg_resources`,
  run `pip install "setuptools<81"`.
* Keep NumPy below 2.0 (already pinned in requirements.txt).

## How to use

1. **Register students** - *Register Student*: fill the details, capture with the webcam (or upload a photo).
   The 128-d encoding is stored in MongoDB. A face already registered under another roll number is rejected.
2. **Take attendance** - *Take Attendance*: choose the class, press **Start**. Faces get a green box with
   name + roll no; unknown faces a red box. Each student is marked once per day with the exact time.
3. **Dashboard / Records** - totals, today's attendance, 7-day chart, filter logs by date, class, roll no, name.
4. **Reports** - daily, monthly and student-wise with attendance %, then *Download CSV / Excel*.

## Design notes

* **Streaming approach:** the browser captures a frame every ~0.6 s, downsizes it to 480 px, and POSTs it to
  `/api/recognize/`; the server returns boxes + identities, which are drawn on a canvas overlay.
* **No duplicates:** a unique MongoDB index on `(roll_no, date)` plus an atomic upsert.
* **Working days:** for percentages, a class working day = a date with at least one attendance record for that class.
* **Accuracy:** `FACE_TOLERANCE` (default 0.50) - lower is stricter. Set `FACE_DETECTION_MODEL=cnn` only with a GPU build of dlib.
* **Out of scope (as per synopsis):** liveness detection (a printed photo can fool it), masked faces, mobile app, ERP, multi-camera.
* **Production:** set `DJANGO_DEBUG=0`, a real `DJANGO_SECRET_KEY`, HTTPS, and serve `/media/` through your web server.
