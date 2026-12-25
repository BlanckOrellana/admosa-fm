def normalize_username(request, credentials):
    value = ""
    if credentials:
        value = credentials.get("email") or credentials.get("username") or ""
    if not value:
        value = request.POST.get("email", "")
    return value.strip().lower()
