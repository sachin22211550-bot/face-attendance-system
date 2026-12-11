from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    path("students/", views.student_list, name="student_list"),
    path("students/register/", views.register_student, name="register_student"),
    path("students/<str:roll_no>/delete/", views.delete_student, name="delete_student"),

    path("attendance/live/", views.live_attendance, name="live_attendance"),
    path("api/recognize/", views.api_recognize, name="api_recognize"),

    path("records/", views.records, name="records"),
    path("reports/", views.reports_view, name="reports"),
]
