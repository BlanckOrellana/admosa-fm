import logging
import time
import uuid

from django.contrib.auth import SESSION_KEY, logout
from django.shortcuts import render

from core.logging import log_duration, reset_request_id, set_request_id

logger = logging.getLogger(__name__)

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = str(uuid.uuid4())
        request.request_id = request_id
        token = set_request_id(request_id)
        start = time.monotonic()
        route = (
            getattr(getattr(request, "resolver_match", None), "route", None)
            or "unmatched"
        )
        try:
            response = self.get_response(request)
        except Exception as exc:
            logger.error(
                "request_failed",
                extra={
                    "route": route,
                    "method": request.method,
                    "duration_ms": log_duration(start),
                    "exception_class": type(exc).__name__,
                },
            )
            raise
        else:
            response["X-Request-ID"] = request_id
            logger.info(
                "request_completed",
                extra={
                    "route": route,
                    "method": request.method,
                    "status": response.status_code,
                    "duration_ms": log_duration(start),
                },
            )
            return response
        finally:
            reset_request_id(token)


class ActiveUserMiddleware:
    EXEMPT_PREFIXES = ("/static/", "/healthz", "/accounts/login/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(self.EXEMPT_PREFIXES):
            return self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not user.is_active:
            logout(request)
            return render(request, "403.html", status=403)
        if user is not None and not user.is_authenticated:
            session_user_id = request.session.get(SESSION_KEY)
            if session_user_id:
                from accounts.models import User

                stored_user = (
                    User.objects.filter(pk=session_user_id)
                    .only("pk", "is_active")
                    .first()
                )
                if stored_user is not None and not stored_user.is_active:
                    logout(request)
                    return render(request, "403.html", status=403)
        return self.get_response(request)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CSP_HEADER)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        return response
