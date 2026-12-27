import logging

from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.utils.translation import gettext

from core.health import HealthService

logger = logging.getLogger(__name__)


def home(request):
    if request.user.is_authenticated and request.user.is_active:
        return redirect("documents:file_list")
    return redirect("accounts:login")


def health(request):
    if request.method != "GET":
        return JsonResponse({"detail": gettext("Method not allowed.")}, status=405)
    healthy, checks = HealthService().check()
    return JsonResponse(
        {
            "status": "ok" if healthy else "error",
            "checks": checks,
        },
        status=200 if healthy else 503,
    )


def _error_response(template_name, status):
    return HttpResponse(render_to_string(template_name), status=status)


def csrf_failure(request, reason=""):
    return _error_response("403.html", 403)


def permission_denied(request, exception=None):
    return _error_response("403.html", 403)


def page_not_found(request, exception=None):
    return _error_response("404.html", 404)


def server_error(request):
    return _error_response("500.html", 500)
