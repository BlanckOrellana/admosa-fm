import pytest
from django.urls import reverse

from accounts.models import Role
from organization.models import Area, ManagerArea
from organization.services import (
    AreaAdministrationError,
    AreaAdministrationService,
    AreaDeactivationBlocked,
)

PASSWORD = "Correct-Horse-Battery-42!"


def test_create_area_trims_name_and_rejects_case_insensitive_duplicates(area):
    service = AreaAdministrationService()
    finance = service.create_area(" Finance ")
    assert finance.name == "Finance"
    with pytest.raises(AreaAdministrationError, match="already exists"):
        service.create_area("FINANCE")
    with pytest.raises(AreaAdministrationError, match="already exists"):
        service.create_area("operations")


@pytest.mark.parametrize("role", [Role.STANDARD_USER, Role.AREA_MANAGER])
def test_deactivation_blocked_by_active_home_area_users(area, make_user, role):
    user = make_user("home@example.test", role, area)
    with pytest.raises(AreaDeactivationBlocked):
        AreaAdministrationService().update_area(area, area.name, False)
    area.refresh_from_db()
    assert area.is_active is True

    user.is_active = False
    user.full_clean()
    user.save(update_fields=["is_active"])
    updated = AreaAdministrationService().update_area(area, area.name, False)
    assert updated.is_active is False


def test_manager_assignments_do_not_block_deactivation(area, make_user):
    manager = make_user("manager@example.test", Role.MANAGER)
    ManagerArea.objects.create(manager=manager, area=area)
    updated = AreaAdministrationService().update_area(area, "Renamed", False)
    assert updated.is_active is False
    assert updated.name == "Renamed"
    assert ManagerArea.objects.filter(manager=manager, area=area).exists()


def test_area_counts_include_active_home_users_and_assignments(
    area, finance_area, make_user
):
    make_user("active@example.test", Role.STANDARD_USER, area)
    inactive = make_user("inactive@example.test", Role.AREA_MANAGER, area)
    inactive.is_active = False
    inactive.full_clean()
    inactive.save(update_fields=["is_active"])
    manager = make_user("manager@example.test", Role.MANAGER)
    ManagerArea.objects.create(manager=manager, area=area)
    ManagerArea.objects.create(manager=manager, area=finance_area)

    area = AreaAdministrationService().areas_with_counts().get(pk=area.pk)
    assert area.active_home_user_count == 1
    assert area.manager_assignment_count == 1


def test_non_admin_cannot_access_area_administration(client, standard_user, area):
    client.force_login(standard_user)
    for name, args in (
        ("organization:area_list", []),
        ("organization:area_create", []),
        ("organization:area_edit", [area.pk]),
    ):
        response = client.get(reverse(name, args=args))
        assert response.status_code == 403
        assert "Access denied" in response.content.decode()


def test_admin_area_views_create_edit_and_blocked_deactivation(
    client, admin_user, standard_user, area
):
    client.force_login(admin_user)
    response = client.get(reverse("organization:area_list"))
    assert response.status_code == 200
    content = response.content.decode()
    assert area.name in content
    assert "Create area" in content

    response = client.post(
        reverse("organization:area_create"),
        {"name": " Support ", "is_active": "on"},
    )
    assert response.status_code == 303
    assert response.url == reverse("organization:area_list")
    support = Area.objects.get(name="Support")
    assert support.is_active is True

    response = client.post(reverse("organization:area_create"), {"name": "support"})
    assert response.status_code == 200
    assert "already exists" in response.content.decode()
    assert Area.objects.filter(name__iexact="support").count() == 1

    response = client.get(reverse("organization:area_edit", args=[area.pk]))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Active home-area users: 1" in content
    assert "Manager assignments: 0" in content

    response = client.post(
        reverse("organization:area_edit", args=[area.pk]),
        {"name": area.name, "is_active": ""},
    )
    assert response.status_code == 200
    assert "cannot be deactivated" in response.content.decode()
    area.refresh_from_db()
    assert area.is_active is True
    assert standard_user.area_id == area.pk

    response = client.post(
        reverse("organization:area_edit", args=[area.pk]),
        {"name": "Operations Updated", "is_active": "on"},
    )
    assert response.status_code == 303
    area.refresh_from_db()
    assert area.name == "Operations Updated"
    assert area.is_active is True
