from core.authorization import AuthorizationService


def navigation(request):
    authorization = AuthorizationService()
    user = getattr(request, "user", None)
    return {
        "nav_can_upload": authorization.can_upload(user),
        "nav_can_view_audit": authorization.can_view_audit(user),
        "nav_can_manage_users": authorization.can_manage_users(user),
        "nav_can_manage_areas": authorization.can_manage_areas(user),
    }
