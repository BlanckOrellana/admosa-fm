from django.contrib import messages
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import gettext

from core.http import redirect_see_other
from core.mixins import require_authorization
from organization.forms import AreaForm
from organization.models import Area
from organization.services import (
    AreaAdministrationError,
    AreaAdministrationService,
    AreaDeactivationBlocked,
)


@require_authorization("can_manage_areas")
def area_list(request):
    areas = AreaAdministrationService().areas_with_counts().order_by("name")
    page_obj = Paginator(areas, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "organization/area_list.html",
        {"page_obj": page_obj, "areas": page_obj.object_list},
    )


@require_authorization("can_manage_areas")
def area_create(request):
    if request.method == "POST":
        form = AreaForm(request.POST)
        if form.is_valid():
            try:
                AreaAdministrationService().create_area(
                    form.cleaned_data["name"],
                    form.cleaned_data["is_active"],
                )
            except (AreaAdministrationError, DjangoValidationError) as exc:
                if isinstance(exc, DjangoValidationError):
                    for errors in exc.message_dict.values():
                        for error in errors:
                            form.add_error(None, error)
                else:
                    form.add_error(None, str(exc))
            else:
                messages.success(request, gettext("Area created."))
                return redirect_see_other(reverse("organization:area_list"))
    else:
        form = AreaForm()
    return render(
        request,
        "organization/area_form.html",
        {"form": form, "mode": "create"},
    )


@require_authorization("can_manage_areas")
def area_edit(request, pk):
    area = get_object_or_404(Area, pk=pk)
    service = AreaAdministrationService()
    if request.method == "POST":
        form = AreaForm(request.POST, instance=area)
        if form.is_valid():
            try:
                service.update_area(
                    area,
                    form.cleaned_data["name"],
                    form.cleaned_data["is_active"],
                )
            except AreaDeactivationBlocked as exc:
                form.add_error("is_active", str(exc))
            except (AreaAdministrationError, DjangoValidationError) as exc:
                if isinstance(exc, DjangoValidationError):
                    for errors in exc.message_dict.values():
                        for error in errors:
                            form.add_error(None, error)
                else:
                    form.add_error(None, str(exc))
            else:
                messages.success(request, gettext("Area updated."))
                return redirect_see_other(reverse("organization:area_list"))
    else:
        form = AreaForm(instance=area)
    return render(
        request,
        "organization/area_form.html",
        {
            "form": form,
            "mode": "edit",
            "area": area,
            "active_home_user_count": service.active_home_user_count(area),
            "manager_assignment_count": service.manager_assignment_count(area),
        },
    )
