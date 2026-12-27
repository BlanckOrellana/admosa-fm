from django.urls import include, path

handler403 = "core.views.permission_denied"
handler404 = "core.views.page_not_found"
handler500 = "core.views.server_error"

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("core.urls")),
    path("", include("accounts.urls")),
    path("", include("organization.urls")),
    path("", include("documents.urls")),
    path("", include("audit.urls")),
]
