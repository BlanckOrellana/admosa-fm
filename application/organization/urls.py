from django.urls import path

from organization import views

app_name = "organization"

urlpatterns = [
    path("manage/areas/", views.area_list, name="area_list"),
    path("manage/areas/new/", views.area_create, name="area_create"),
    path("manage/areas/<int:pk>/edit/", views.area_edit, name="area_edit"),
]
