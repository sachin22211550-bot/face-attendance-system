"""Session-based access control for views (users live in MongoDB, not Django's auth app)."""
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect


def login_required(view):
    """Allow only logged-in admins/teachers. API paths get a JSON 401 instead of a redirect."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.session.get("username"):
            if request.path.startswith("/api/"):
                return JsonResponse({"error": "Authentication required."}, status=401)
            query = urlencode({"next": request.get_full_path()})
            return redirect(f"{settings.LOGIN_URL}?{query}")
        return view(request, *args, **kwargs)
    return wrapper


def admin_required(view):
    """Allow only users whose role is 'admin'."""
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.session.get("role") != "admin":
            messages.error(request, "Only administrators can do that.")
            return redirect("dashboard")
        return view(request, *args, **kwargs)
    return wrapper
