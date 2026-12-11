"""
Views for the Automatic Face Attendance System.

Modules
-------
1. Login / logout                     -> login_view, logout_view
2. Student registration               -> register_student, student_list, delete_student
3. Live face attendance               -> live_attendance (page) + api_recognize (JSON endpoint)
4. Dashboard & attendance records     -> dashboard, records
5. Reports + CSV/Excel export         -> reports_view
"""
import json
import logging
import re
from datetime import datetime, timedelta

import cv2
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from pymongo.errors import DuplicateKeyError, PyMongoError

from . import face_utils, reports
from .db import attendance, distinct_classes, students, today_str, users
from .decorators import admin_required, login_required
from .services import mark_attendance

log = logging.getLogger(__name__)


# ==========================================================================
# Module 1 - Authentication
# ==========================================================================
def login_view(request):
    if request.session.get("username"):
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        try:
            user = users().find_one({"username": username})
        except PyMongoError:
            messages.error(request, "Cannot reach MongoDB. Is the MongoDB service running?")
            return render(request, "attendance/login.html")

        if user and check_password(password, user["password_hash"]):
            request.session.flush()            # new session -> prevents session fixation
            request.session["username"] = user["username"]
            request.session["name"] = user.get("name", user["username"])
            request.session["role"] = user["role"]
            target = request.POST.get("next") or request.GET.get("next") or ""
            if target and url_has_allowed_host_and_scheme(target, {request.get_host()}):
                return redirect(target)
            return redirect("dashboard")
        messages.error(request, "Invalid username or password.")

    return render(request, "attendance/login.html", {"next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    request.session.flush()
    messages.success(request, "You have been logged out.")
    return redirect("login")


# ==========================================================================
# Module 2 - Student registration
# ==========================================================================
def _safe_filename(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", text)


@login_required
def register_student(request):
    ctx = {"classes": distinct_classes(), "form": {}}
    if request.method != "POST":
        return render(request, "attendance/register_student.html", ctx)

    form = {k: request.POST.get(k, "").strip() for k in ("name", "roll_no", "class_name", "email")}
    ctx["form"] = form

    # ---- basic validation -------------------------------------------------
    if not (form["name"] and form["roll_no"] and form["class_name"]):
        messages.error(request, "Name, Roll No / PRN and Class are required.")
        return render(request, "attendance/register_student.html", ctx)
    if form["email"]:
        try:
            validate_email(form["email"])
        except ValidationError:
            messages.error(request, "Please enter a valid e-mail address.")
            return render(request, "attendance/register_student.html", ctx)
    if students().find_one({"roll_no": form["roll_no"]}, {"_id": 1}):
        messages.error(request, f"Roll No {form['roll_no']} is already registered.")
        return render(request, "attendance/register_student.html", ctx)

    # ---- get the photo: uploaded file (fallback) OR webcam capture --------
    try:
        upload = request.FILES.get("image_file")
        if upload:
            bgr = face_utils.decode_image_bytes(upload.read())
        else:
            bgr = face_utils.decode_data_url(request.POST.get("image_data", ""))
        bgr = face_utils.shrink(bgr, 800)

        encoding = face_utils.encode_single_face(bgr)      # 128 floats

        # Stop one person being registered under two roll numbers (proxy risk).
        known_enc, known_meta = face_utils.get_known_faces()
        match, _ = face_utils.find_match(encoding, known_enc, known_meta, tolerance=0.45)
        if match:
            raise ValueError(f"This face is already registered as {match['name']} ({match['roll_no']}).")
    except ValueError as exc:
        messages.error(request, str(exc))
        return render(request, "attendance/register_student.html", ctx)
    except ImportError as exc:
        messages.error(request, str(exc))
        return render(request, "attendance/register_student.html", ctx)

    # ---- save photo + MongoDB document -----------------------------------
    relative_path = f"students/{_safe_filename(form['roll_no'])}.jpg"
    absolute_path = settings.MEDIA_ROOT / relative_path
    absolute_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(absolute_path), bgr)

    try:
        students().insert_one({
            "roll_no": form["roll_no"],
            "name": form["name"],
            "class_name": form["class_name"],
            "email": form["email"],
            "face_encoding": encoding,
            "image_path": relative_path,
            "registered_by": request.session["username"],
            "created_at": datetime.now(),
        })
    except DuplicateKeyError:
        absolute_path.unlink(missing_ok=True)
        messages.error(request, f"Roll No {form['roll_no']} is already registered.")
        return render(request, "attendance/register_student.html", ctx)

    face_utils.invalidate_cache()
    messages.success(request, f"{form['name']} ({form['roll_no']}) registered successfully.")
    return redirect("register_student")


@login_required
def student_list(request):
    q = request.GET.get("q", "").strip()
    class_name = request.GET.get("class_name", "").strip()
    query = {}
    if class_name:
        query["class_name"] = class_name
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"name": rx}, {"roll_no": rx}]
    items = list(students().find(query, {"face_encoding": 0}).sort("roll_no", 1))
    return render(request, "attendance/students.html", {
        "students": items, "classes": distinct_classes(), "q": q, "class_name": class_name})


@admin_required
@require_POST
def delete_student(request, roll_no):
    student = students().find_one_and_delete({"roll_no": roll_no})
    if student:
        if student.get("image_path"):
            (settings.MEDIA_ROOT / student["image_path"]).unlink(missing_ok=True)
        face_utils.invalidate_cache()
        messages.success(request, f"{student['name']} was removed. Past attendance records were kept.")
    return redirect("student_list")


# ==========================================================================
# Module 3 - Live attendance
# ==========================================================================
@login_required
def live_attendance(request):
    return render(request, "attendance/live_attendance.html", {"classes": distinct_classes()})


@require_POST
@login_required
def api_recognize(request):
    """
    Receive ONE video frame (base64 JPEG) from the browser, detect & identify
    faces, mark attendance (once per student per day) and return JSON:

      {"frame": {"width": 480, "height": 360},
       "faces": [{"box": [top,right,bottom,left], "matched": true,
                  "roll_no": "...", "name": "...", "class_name": "...",
                  "newly_marked": true, "time": "09:15:02"}]}
    """
    try:
        payload = json.loads(request.body or b"{}")
        bgr = face_utils.decode_data_url(payload.get("image", ""))
        class_name = (payload.get("class_name") or "").strip()
        should_mark = bool(payload.get("mark", True))
    except (ValueError, TypeError) as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    try:
        found, width, height = face_utils.recognize_faces(bgr, class_name)
        faces = []
        for item in found:
            student = item["student"]
            face = {"box": item["box"], "matched": student is not None}
            if student:
                face.update(roll_no=student["roll_no"], name=student["name"],
                            class_name=student["class_name"])
                if should_mark:
                    newly, time_str = mark_attendance(student)
                    face.update(newly_marked=newly, time=time_str)
            faces.append(face)
    except ImportError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except PyMongoError:
        return JsonResponse({"error": "MongoDB is not reachable."}, status=503)
    except Exception:
        log.exception("Face recognition failed")
        return JsonResponse({"error": "Recognition failed on the server."}, status=500)

    return JsonResponse({"frame": {"width": width, "height": height}, "faces": faces})


# ==========================================================================
# Module 4 - Dashboard & attendance records
# ==========================================================================
@login_required
def dashboard(request):
    today = today_str()
    total_students = students().count_documents({})
    present_today = attendance().count_documents({"date": today})

    # Attendance count for each of the last 7 days (for the chart).
    days = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
    per_day = {r["_id"]: r["n"] for r in attendance().aggregate([
        {"$match": {"date": {"$gte": days[0], "$lte": days[-1]}}},
        {"$group": {"_id": "$date", "n": {"$sum": 1}}}])}
    trend = {"labels": [d[5:] for d in days], "values": [per_day.get(d, 0) for d in days]}

    return render(request, "attendance/dashboard.html", {
        "today": today,
        "total_students": total_students,
        "present_today": present_today,
        "absent_today": max(total_students - present_today, 0),
        "percent_today": round(present_today * 100 / total_students, 1) if total_students else 0,
        "recent": list(attendance().find({"date": today}).sort("time", -1).limit(10)),
        "trend": trend,
    })


@login_required
def records(request):
    """Searchable / filterable attendance log (filter by date, class, roll no, name)."""
    f = {k: request.GET.get(k, "").strip() for k in ("date", "class_name", "roll_no", "q")}
    query = {}
    if reports.valid_date(f["date"]):
        query["date"] = f["date"]
    if f["class_name"]:
        query["class_name"] = f["class_name"]
    if f["roll_no"]:
        query["roll_no"] = {"$regex": re.escape(f["roll_no"]), "$options": "i"}
    if f["q"]:
        query["student_name"] = {"$regex": re.escape(f["q"]), "$options": "i"}

    per_page = 50
    try:
        page = max(int(request.GET.get("page", 1)), 1)
    except ValueError:
        page = 1
    total = attendance().count_documents(query)
    logs = list(attendance().find(query).sort([("date", -1), ("time", -1)])
                .skip((page - 1) * per_page).limit(per_page))

    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "attendance/records.html", {
        "logs": logs, "total": total, "filters": f, "classes": distinct_classes(),
        "page": page, "has_prev": page > 1, "has_next": page * per_page < total,
        "querystring": params.urlencode(),
    })


# ==========================================================================
# Module 5 - Reports + export
# ==========================================================================
@login_required
def reports_view(request):
    g = request.GET
    rtype = g.get("type", "daily")
    class_name = g.get("class_name", "").strip()
    date = reports.valid_date(g.get("date")) or today_str()
    month = reports.valid_month(g.get("month")) or datetime.now().strftime("%Y-%m")
    roll_no = g.get("roll_no", "").strip()
    date_from = reports.valid_date(g.get("date_from"))
    date_to = reports.valid_date(g.get("date_to"))

    report = None
    if rtype == "monthly":
        report = reports.monthly_report(month, class_name)
    elif rtype == "student":
        if roll_no:
            report = reports.student_report(roll_no, date_from, date_to)
            if report is None:
                messages.error(request, f"No student found with Roll No '{roll_no}'.")
        else:
            messages.info(request, "Enter a Roll No / PRN to build a student-wise report.")
    else:
        rtype = "daily"
        report = reports.daily_report(date, class_name)

    export = g.get("export")
    if report and export == "csv":
        return reports.export_csv(report)
    if report and export == "xlsx":
        return reports.export_xlsx(report)

    params = g.copy()
    params.pop("export", None)
    return render(request, "attendance/reports.html", {
        "report": report, "rtype": rtype, "classes": distinct_classes(),
        "class_name": class_name, "date": date, "month": month, "roll_no": roll_no,
        "date_from": date_from, "date_to": date_to,
        "export_qs": params.urlencode(),
        "all_students": list(students().find({}, {"roll_no": 1, "name": 1}).sort("roll_no", 1)),
    })
