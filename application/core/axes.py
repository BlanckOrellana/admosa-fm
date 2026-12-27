from django.shortcuts import render
from django.utils.translation import gettext

from accounts.constants import GENERIC_LOGIN_ERROR, THROTTLE_RETRY_AFTER_SECONDS
from accounts.forms import LoginForm


def lockout_response(request, original_response=None, credentials=None):
    if getattr(original_response, "status_code", None) == 429:
        return original_response
    response = render(
        request,
        "accounts/login.html",
        {
            "form": LoginForm(),
            "error": gettext(GENERIC_LOGIN_ERROR),
        },
        status=429,
    )
    response["Retry-After"] = str(THROTTLE_RETRY_AFTER_SECONDS)
    return response
