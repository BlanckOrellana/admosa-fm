from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.authorization import AuthorizationService
from core.http import redirect_see_other
from core.mixins import login_required_htmx
from documents.forms import FileUploadForm
from documents.services import (
    FileOperationError,
    FilePermissionDenied,
    FileService,
    UploadValidationError,
)


def _is_htmx(request):
    return request.headers.get("HX-Request", "").lower() == "true"


@require_GET
@login_required_htmx
def file_list(request):
    authorization = AuthorizationService()
    files = authorization.allowed_file_queryset(request.user).select_related(
        "owner", "area_at_upload"
    )
    q = (request.GET.get("q") or "").strip()[:255]
    if q:
        files = files.filter(original_filename__icontains=q)
    page_obj = Paginator(files, 20).get_page(request.GET.get("page"))
    rows = [
        {
            "file": file_record,
            "can_download": authorization.can_download_file(request.user, file_record),
            "can_delete": authorization.can_delete_file(request.user, file_record),
        }
        for file_record in page_obj.object_list
    ]
    context = {"page_obj": page_obj, "q": q, "file_rows": rows}
    template = (
        "documents/_file_list.html" if _is_htmx(request) else "documents/file_list.html"
    )
    response = render(request, template, context)
    patch_vary_headers(response, ("HX-Request",))
    return response


@require_http_methods(["GET", "POST"])
@login_required_htmx
def file_upload(request):
    authorization = AuthorizationService()
    if not authorization.can_upload(request.user):
        return render(request, "403.html", status=403)

    service = FileService()
    extra_error = ""
    if request.method == "POST":
        form = FileUploadForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                uploaded_file = service.validate_request_files(request.FILES)
                service.upload(request, request.user, uploaded_file=uploaded_file)
            except FilePermissionDenied:
                return render(request, "403.html", status=403)
            except UploadValidationError as exc:
                extra_error = exc.message
            except FileOperationError:
                return render(request, "500.html", status=500)
            else:
                messages.success(request, gettext("File uploaded."))
                return redirect_see_other(reverse("documents:file_list"))
    else:
        form = FileUploadForm()
    return render(
        request,
        "documents/file_upload.html",
        {"form": form, "extra_error": extra_error},
        status=200,
    )


@require_GET
@login_required_htmx
def file_download(request, file_id):
    service = FileService()
    try:
        response = service.download(request, request.user, file_id)
    except FileOperationError:
        return render(request, "500.html", status=500)
    if response is None:
        return render(request, "404.html", status=404)
    return response


@require_POST
@login_required_htmx
def file_delete(request, file_id):
    service = FileService()
    try:
        deleted = service.delete(request, request.user, file_id)
    except FileOperationError:
        return render(request, "500.html", status=500)
    if not deleted:
        return render(request, "404.html", status=404)
    messages.success(request, gettext("File deleted."))
    return redirect_see_other(reverse("documents:file_list"))
