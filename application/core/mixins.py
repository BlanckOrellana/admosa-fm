from functools import wraps
from urllib.parse import urlencode

from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from core.authorization import AuthorizationService


def _is_htmx(request):
    return request.headers.get("HX-Request", "").lower() == "true"


def _unauthenticated_response(request):
    if request.user.is_authenticated:
        return None
    next_url = request.get_full_path()
    login_url = reverse("accounts:login")
    if _is_htmx(request):
        response = HttpResponse(status=401)
        response["HX-Redirect"] = f"{login_url}?{urlencode({'next': next_url})}"
        return response
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = ""
    return redirect(
        f"{login_url}?{urlencode({'next': next_url})}" if next_url else login_url
    )


def login_required_htmx(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        response = _unauthenticated_response(request)
        if response is not None:
            return response
        return view(request, *args, **kwargs)

    return wrapped


def require_authorization(predicate_name):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            response = _unauthenticated_response(request)
            if response is not None:
                return response
            authorization = AuthorizationService()
            if not getattr(authorization, predicate_name)(request.user):
                return render(request, "403.html", status=403)
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
