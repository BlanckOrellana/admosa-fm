from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import render
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext
from django.views.decorators.http import require_GET

from audit.models import AuditEvent
from core.authorization import AuthorizationService
from core.mixins import login_required_htmx


def _is_htmx(request):
    return request.headers.get("HX-Request", "").lower() == "true"


@require_GET
@login_required_htmx
def audit_list(request):
    authorization = AuthorizationService()
    if not authorization.can_view_audit(request.user):
        return render(request, "403.html", status=403)

    events = authorization.allowed_audit_queryset(request.user)
    action = (request.GET.get("action") or "").strip()
    valid_actions = {value for value, _label in AuditEvent.ActionType.choices}
    if action and action not in valid_actions:
        return HttpResponseBadRequest(gettext("Invalid action filter."))
    if action:
        events = events.filter(action_type=action)

    page_obj = Paginator(events, 20).get_page(request.GET.get("page"))
    context = {
        "page_obj": page_obj,
        "events": page_obj.object_list,
        "action": action,
        "action_choices": AuditEvent.ActionType.choices,
    }
    template = (
        "audit/_event_list.html" if _is_htmx(request) else "audit/audit_list.html"
    )
    response = render(request, template, context)
    patch_vary_headers(response, ("HX-Request",))
    return response
