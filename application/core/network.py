import ipaddress

from django.conf import settings


def get_client_ip(request):
    raw_ip = ""
    if getattr(settings, "TRUST_PROXY_HEADERS", False):
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded_for:
            raw_ip = forwarded_for.split(",")[0].strip()

    if not raw_ip:
        raw_ip = request.META.get("REMOTE_ADDR", "").strip()

    try:
        return str(ipaddress.ip_address(raw_ip))
    except ValueError:
        return None


def get_user_agent(request):
    return (request.META.get("HTTP_USER_AGENT") or "")[:512]
