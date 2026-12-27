from django.contrib import messages
from django.contrib.auth import logout as auth_logout
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext
from django.views.decorators.http import require_POST

from accounts.constants import GENERIC_LOGIN_ERROR, THROTTLE_RETRY_AFTER_SECONDS
from accounts.forms import LoginForm, UserCreateForm, UserEditForm
from accounts.models import User
from accounts.services import UserAdministrationError, UserAdministrationService
from accounts.services_auth import LoginService
from audit.services import AuditService
from core.http import redirect_see_other
from core.mixins import login_required_htmx, require_authorization


def _safe_next(request, candidate):
    if not candidate:
        return ""
    if not url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return ""
    if not candidate.startswith("/") or candidate.startswith("//"):
        return ""
    return candidate


def login_view(request):
    if request.method == "GET":
        if request.user.is_authenticated and request.user.is_active:
            return redirect("documents:file_list")
        form = LoginForm()
        return render(
            request,
            "accounts/login.html",
            {"form": form, "next": _safe_next(request, request.GET.get("next"))},
        )

    form = LoginForm(request.POST)
    next_url = _safe_next(request, request.POST.get("next") or request.GET.get("next"))
    if not form.is_valid():
        response = render(
            request,
            "accounts/login.html",
            {
                "form": form,
                "next": next_url,
                "error": gettext(GENERIC_LOGIN_ERROR),
            },
        )
        return response

    result = LoginService().authenticate(
        request,
        form.cleaned_data["email"],
        form.cleaned_data["password"],
    )
    if result.throttled:
        response = render(
            request,
            "accounts/login.html",
            {
                "form": form,
                "next": next_url,
                "error": gettext(GENERIC_LOGIN_ERROR),
            },
            status=429,
        )
        response["Retry-After"] = str(THROTTLE_RETRY_AFTER_SECONDS)
        return response
    if not result.succeeded:
        return render(
            request,
            "accounts/login.html",
            {
                "form": form,
                "next": next_url,
                "error": gettext(GENERIC_LOGIN_ERROR),
            },
        )
    return redirect_see_other(next_url or reverse("documents:file_list"))


@require_POST
@login_required_htmx
def logout_view(request):
    AuditService().logout(request, request.user)
    auth_logout(request)
    return redirect_see_other(reverse("accounts:login"))


@require_authorization("can_manage_users")
def user_list(request):
    users = (
        User.objects.select_related("area")
        .prefetch_related("managed_areas__area")
        .order_by("email")
    )
    page_obj = Paginator(users, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "accounts/user_list.html",
        {"page_obj": page_obj, "users": page_obj.object_list},
    )


@require_authorization("can_manage_users")
def user_create(request):
    if request.method == "POST":
        form = UserCreateForm(request.POST, request_user=request.user)
        if form.is_valid():
            try:
                UserAdministrationService().create_user(form.cleaned_data)
            except (UserAdministrationError, DjangoValidationError) as exc:
                if isinstance(exc, DjangoValidationError):
                    for errors in exc.message_dict.values():
                        for error in errors:
                            form.add_error(None, error)
                else:
                    form.add_error(None, str(exc))
            else:
                messages.success(request, gettext("User created."))
                return redirect_see_other(reverse("accounts:user_list"))
    else:
        form = UserCreateForm(request_user=request.user)
    return render(request, "accounts/user_form.html", {"form": form, "mode": "create"})


@require_authorization("can_manage_users")
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = UserEditForm(request.POST, instance=user, request_user=request.user)
        if form.is_valid():
            try:
                UserAdministrationService().update_user(
                    user, form.cleaned_data, actor=request.user
                )
            except (UserAdministrationError, DjangoValidationError) as exc:
                if isinstance(exc, DjangoValidationError):
                    for errors in exc.message_dict.values():
                        for error in errors:
                            form.add_error(None, error)
                else:
                    form.add_error(None, str(exc))
            else:
                messages.success(request, gettext("User updated."))
                return redirect_see_other(reverse("accounts:user_list"))
    else:
        form = UserEditForm(instance=user, request_user=request.user)
    return render(
        request,
        "accounts/user_form.html",
        {"form": form, "mode": "edit", "edited_user": user},
    )
