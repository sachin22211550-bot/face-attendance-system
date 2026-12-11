"""
Report builders (daily / monthly / student-wise) and CSV / Excel export.

Every builder returns a dict:
    {"title": str, "columns": [str], "rows": [[...]], "summary": [(label, value)], "filename": str}

Definition used for percentages
-------------------------------
A class "working day" is any date on which at least one attendance record
exists for that class.  Attendance % = days present / working days * 100.
"""
import re
from datetime import datetime
from io import BytesIO

import pandas as pd
from django.conf import settings
from django.http import HttpResponse

from .db import attendance, students


# ---------------------------------------------------------------- validation
def valid_date(value):
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def valid_month(value):
    return value if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value or "") else ""


def _pct(part, whole):
    return round(part * 100.0 / whole, 2) if whole else 0.0


def _class_filter(class_name):
    return {"class_name": class_name} if class_name else {}


# ------------------------------------------------------------------- daily
def daily_report(date, class_name=""):
    roster = list(students().find(_class_filter(class_name),
                                  {"roll_no": 1, "name": 1, "class_name": 1}).sort("roll_no", 1))
    present = {a["roll_no"]: a for a in attendance().find({"date": date, **_class_filter(class_name)})}

    rows, n_present = [], 0
    for s in roster:
        rec = present.get(s["roll_no"])
        n_present += bool(rec)
        rows.append([s["roll_no"], s["name"], s["class_name"],
                     "Present" if rec else "Absent", rec["time"] if rec else "-"])
    total = len(roster)
    return {
        "title": f"Daily Attendance Report - {date}" + (f" - {class_name}" if class_name else ""),
        "columns": ["Roll No", "Name", "Class", "Status", "Time"],
        "rows": rows,
        "summary": [("Total students", total), ("Present", n_present),
                    ("Absent", total - n_present), ("Attendance %", _pct(n_present, total))],
        "filename": f"daily_report_{date}" + (f"_{class_name}" if class_name else ""),
    }


# ----------------------------------------------------------------- monthly
def monthly_report(month, class_name=""):
    month_filter = {"date": {"$regex": f"^{month}-"}, **_class_filter(class_name)}
    working_days = len(attendance().distinct("date", month_filter))

    counts = {r["_id"]: r["n"] for r in attendance().aggregate(
        [{"$match": month_filter}, {"$group": {"_id": "$roll_no", "n": {"$sum": 1}}}])}

    roster = list(students().find(_class_filter(class_name),
                                  {"roll_no": 1, "name": 1, "class_name": 1}).sort("roll_no", 1))
    rows, pcts = [], []
    for s in roster:
        days = counts.get(s["roll_no"], 0)
        pct = _pct(days, working_days)
        pcts.append(pct)
        remark = "Shortage" if working_days and pct < settings.LOW_ATTENDANCE_THRESHOLD else "OK"
        rows.append([s["roll_no"], s["name"], s["class_name"], working_days,
                     days, working_days - days, pct, remark])
    average = round(sum(pcts) / len(pcts), 2) if pcts else 0.0
    return {
        "title": f"Monthly Attendance Report - {month}" + (f" - {class_name}" if class_name else ""),
        "columns": ["Roll No", "Name", "Class", "Working Days", "Present", "Absent",
                    "Attendance %", "Remark"],
        "rows": rows,
        "summary": [("Working days", working_days), ("Students", len(roster)),
                    ("Average attendance %", average),
                    (f"Below {settings.LOW_ATTENDANCE_THRESHOLD:g}%",
                     sum(1 for r in rows if r[7] == "Shortage"))],
        "filename": f"monthly_report_{month}" + (f"_{class_name}" if class_name else ""),
    }


# ------------------------------------------------------------ student-wise
def student_report(roll_no, date_from="", date_to=""):
    student = students().find_one({"roll_no": roll_no}, {"face_encoding": 0})
    if not student:
        return None

    date_filter = {}
    if date_from:
        date_filter["$gte"] = date_from
    if date_to:
        date_filter["$lte"] = date_to
    extra = {"date": date_filter} if date_filter else {}

    working_dates = sorted(attendance().distinct(
        "date", {"class_name": student["class_name"], **extra}))
    records = {a["date"]: a for a in attendance().find({"roll_no": roll_no, **extra})}

    rows, n_present = [], 0
    for d in working_dates:
        rec = records.get(d)
        n_present += bool(rec)
        weekday = datetime.strptime(d, "%Y-%m-%d").strftime("%A")
        rows.append([d, weekday, "Present" if rec else "Absent", rec["time"] if rec else "-"])
    total = len(working_dates)
    pct = _pct(n_present, total)
    return {
        "title": f"Student Report - {student['name']} ({roll_no}) - {student['class_name']}",
        "columns": ["Date", "Day", "Status", "Time"],
        "rows": rows,
        "summary": [("Working days", total), ("Present", n_present),
                    ("Absent", total - n_present), ("Attendance %", pct)],
        "filename": f"student_report_{roll_no}",
    }


# ------------------------------------------------------------------ export
def _dataframe(report):
    return pd.DataFrame(report["rows"], columns=report["columns"])


def export_csv(report):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{report["filename"]}.csv"'
    # utf-8-sig so Excel opens non-English names correctly
    response.write("\ufeff" + _dataframe(report).to_csv(index=False))
    return response


def export_xlsx(report):
    buffer = BytesIO()
    df = _dataframe(report)
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Report")
        sheet = writer.sheets["Report"]
        for i, col in enumerate(df.columns, start=1):         # auto-fit column widths
            width = max([len(str(col))] + [len(str(v)) for v in df[col]]) + 2
            sheet.column_dimensions[sheet.cell(row=1, column=i).column_letter].width = min(width, 40)
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{report["filename"]}.xlsx"'
    return response
