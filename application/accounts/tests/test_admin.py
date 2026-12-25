import pytest
from django.urls import reverse

from accounts.forms import UserCreateForm
from accounts.models import Role, User
from accounts.services import UserAdministrationError, UserAdministrationService
from organization.models import Area, ManagerArea
from organization.services import AreaAdministrationService

PASSWORD = "Correct-Horse-Battery-42!"


@pytest.mark.parametrize(
    "role,area_name,managed_names",
    [
        (Role.STANDARD_USER, "operations", []),
        (Role.AREA_MANAGER, "operations", []),
        (Role.MANAGER, None, ["operations", "finance"]),
        (Role.ADMINISTRATOR, None, []),
    ],
)
def test_create_user_roles_and_manager_assignments(
    area, finance_area, role, area_name, managed_names
):
    areas = {"operations": area, "finance": finance_area}
    data = {
        "email": " New.User@Example.Test ",
        "role": role,
        "area": areas.get(area_name),
        "managed_areas": [areas[name] for name in managed_names],
        "is_active": True,
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    user = UserAdministrationService().create_user(data)
    assert user.email == "new.user@example.test"
    assert user.role == role
    assert user.area == areas.get(area_name)
    assert user.check_password(PASSWORD)
    assert user.is_staff is False
    assert user.is_superuser is False
    assert set(user.managed_areas.values_list("area_id", flat=True)) == {
        areas[name].pk for name in managed_names
    }


def test_create_user_validation_rules(area, finance_area):
    service = UserAdministrationService()
    base = {
        "email": "validation@example.test",
        "role": Role.STANDARD_USER,
        "area": area,
        "managed_areas": [],
        "is_active": True,
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    invalid = [
        {**base, "area": None},
        {**base, "managed_areas": [finance_area]},
        {**base, "role": Role.MANAGER, "area": area, "managed_areas": [finance_area]},
        {**base, "role": Role.MANAGER, "area": None, "managed_areas": []},
        {**base, "role": Role.ADMINISTRATOR, "area": area},
        {**base, "role": Role.ADMINISTRATOR, "area": None, "managed_areas": [area]},
    ]
    for data in invalid:
        with pytest.raises(UserAdministrationError):
            service.create_user(data)
    assert not User.objects.filter(email=base["email"]).exists()

    inactive_area = Area.objects.create(name="Dormant", is_active=False)
    with pytest.raises(UserAdministrationError, match="Inactive areas"):
        service.create_user({**base, "area": inactive_area})


@pytest.mark.django_db
def test_create_user_rejects_stale_active_area_instance():
    area = Area.objects.create(name="Dormant stale")
    stale_area = Area.objects.get(pk=area.pk)
    Area.objects.filter(pk=area.pk).update(is_active=False)
    data = {
        "email": "stale.area@example.test",
        "role": Role.STANDARD_USER,
        "area": stale_area,
        "managed_areas": [],
        "is_active": True,
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    with pytest.raises(UserAdministrationError, match="Inactive areas"):
        UserAdministrationService().create_user(data)


def test_create_user_duplicate_email_case_insensitive(standard_user):
    data = {
        "email": "STANDARD@example.test",
        "role": Role.ADMINISTRATOR,
        "area": None,
        "managed_areas": [],
        "is_active": True,
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    with pytest.raises(UserAdministrationError, match="already exists"):
        UserAdministrationService().create_user(data)


def test_update_user_syncs_managed_areas_and_clears_on_role_change(
    area, finance_area, research_area, make_user
):
    service = UserAdministrationService()
    manager = service.create_user(
        {
            "email": "sync.manager@example.test",
            "role": Role.MANAGER,
            "area": None,
            "managed_areas": [area, finance_area],
            "is_active": True,
            "password1": PASSWORD,
            "password2": PASSWORD,
        }
    )
    updated = service.update_user(
        manager,
        {
            "email": manager.email,
            "role": Role.MANAGER,
            "area": None,
            "managed_areas": [finance_area, research_area],
            "is_active": True,
            "password1": "",
        },
    )
    assert set(updated.managed_areas.values_list("area_id", flat=True)) == {
        finance_area.pk,
        research_area.pk,
    }

    updated = service.update_user(
        manager,
        {
            "email": manager.email,
            "role": Role.AREA_MANAGER,
            "area": area,
            "managed_areas": [],
            "is_active": True,
            "password1": "",
        },
    )
    assert updated.area == area
    assert updated.role == Role.AREA_MANAGER
    assert not ManagerArea.objects.filter(manager=updated).exists()

    updated = service.update_user(
        manager,
        {
            "email": manager.email,
            "role": Role.ADMINISTRATOR,
            "area": None,
            "managed_areas": [],
            "is_active": True,
            "password1": "",
        },
    )
    assert updated.area is None
    assert not ManagerArea.objects.filter(manager=updated).exists()


def test_blank_password_preserves_hash_and_new_password_replaces_it(standard_user):
    service = UserAdministrationService()
    original_hash = standard_user.password
    data = {
        "email": standard_user.email,
        "role": standard_user.role,
        "area": standard_user.area,
        "managed_areas": [],
        "is_active": True,
        "password1": "",
    }
    updated = service.update_user(standard_user, data)
    assert updated.password == original_hash
    updated = service.update_user(
        standard_user, {**data, "password1": "Another-Correct-Horse-42!"}
    )
    assert updated.password != original_hash
    assert updated.check_password("Another-Correct-Horse-42!")


def test_existing_inactive_home_area_can_be_retained_by_inactive_user(
    area, standard_user
):
    standard_user.is_active = False
    standard_user.full_clean()
    standard_user.save(update_fields=["is_active"])
    AreaAdministrationService().update_area(area, area.name, False)

    updated = UserAdministrationService().update_user(
        standard_user,
        {
            "email": "standard@example.test",
            "role": Role.STANDARD_USER,
            "area": area,
            "managed_areas": [],
            "is_active": False,
            "password1": "",
        },
    )
    assert updated.area == area
    assert updated.is_active is False

    area.refresh_from_db()
    assert area.is_active is False
    with pytest.raises(UserAdministrationError, match="Inactive areas"):
        UserAdministrationService().update_user(
            standard_user,
            {
                "email": "standard@example.test",
                "role": Role.STANDARD_USER,
                "area": area,
                "managed_areas": [],
                "is_active": True,
                "password1": "",
            },
        )


def test_existing_inactive_manager_assignment_can_be_retained(
    area, manager, admin_user
):
    AreaAdministrationService().update_area(area, area.name, False)
    Area.objects.filter(pk=area.pk).update(is_active=False)
    area.refresh_from_db()
    assert area.is_active is False

    updated = UserAdministrationService().update_user(
        manager,
        {
            "email": manager.email,
            "role": Role.MANAGER,
            "area": None,
            "managed_areas": [area],
            "is_active": True,
            "password1": "",
        },
    )
    assert set(updated.managed_areas.values_list("area_id", flat=True)) == {area.pk}

    dormer = Area.objects.create(name="Dormer", is_active=False)
    with pytest.raises(UserAdministrationError, match="Inactive areas"):
        UserAdministrationService().update_user(
            manager,
            {
                "email": manager.email,
                "role": Role.MANAGER,
                "area": None,
                "managed_areas": [area, dormer],
                "is_active": True,
                "password1": "",
            },
        )


def test_self_role_and_active_status_guards(area, make_user):
    service = UserAdministrationService()
    admin = make_user("first.admin@example.test", Role.ADMINISTRATOR)
    make_user("second.admin@example.test", Role.ADMINISTRATOR)
    with pytest.raises(UserAdministrationError, match="own role"):
        service.update_user(
            admin,
            {
                "email": admin.email,
                "role": Role.STANDARD_USER,
                "area": area,
                "managed_areas": [],
                "is_active": True,
                "password1": "",
            },
            actor=admin,
        )
    with pytest.raises(UserAdministrationError, match="deactivate your own"):
        service.update_user(
            admin,
            {
                "email": admin.email,
                "role": Role.ADMINISTRATOR,
                "area": None,
                "managed_areas": [],
                "is_active": False,
                "password1": "",
            },
            actor=admin,
        )


def test_last_active_administrator_cannot_be_deactivated_or_demoted(area, admin_user):
    service = UserAdministrationService()
    with pytest.raises(UserAdministrationError, match="last active administrator"):
        service.update_user(
            admin_user,
            {
                "email": admin_user.email,
                "role": Role.ADMINISTRATOR,
                "area": None,
                "managed_areas": [],
                "is_active": False,
                "password1": "",
            },
        )
    with pytest.raises(UserAdministrationError, match="last active administrator"):
        service.update_user(
            admin_user,
            {
                "email": admin_user.email,
                "role": Role.STANDARD_USER,
                "area": area,
                "managed_areas": [],
                "is_active": True,
                "password1": "",
            },
        )
    admin_user.refresh_from_db()
    assert admin_user.role == Role.ADMINISTRATOR
    assert admin_user.is_active is True


def test_non_admin_cannot_access_user_administration(client, standard_user, admin_user):
    client.force_login(standard_user)
    for name, args in (
        ("accounts:user_list", []),
        ("accounts:user_create", []),
        ("accounts:user_edit", [admin_user.pk]),
    ):
        response = client.get(reverse(name, args=args))
        assert response.status_code == 403
        assert "Access denied" in response.content.decode()


def test_admin_user_views_create_list_and_edit(
    client, admin_user, manager, area, finance_area
):
    client.force_login(admin_user)
    response = client.get(reverse("accounts:user_list"))
    assert response.status_code == 200
    content = response.content.decode()
    assert manager.email in content
    assert "Operations" in content
    assert "Finance" in content
    assert "Create user" in content

    response = client.post(
        reverse("accounts:user_create"),
        {
            "email": "Created.User@Example.Test",
            "role": Role.STANDARD_USER,
            "area": area.pk,
            "is_active": "on",
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
    )
    assert response.status_code == 303
    assert response.url == reverse("accounts:user_list")
    created = User.objects.get(email="created.user@example.test")
    assert created.area == area
    assert created.check_password(PASSWORD)

    response = client.post(
        reverse("accounts:user_create"),
        {
            "email": "created.user@example.test",
            "role": Role.STANDARD_USER,
            "area": area.pk,
            "is_active": "on",
            "password1": "weak",
            "password2": "weak",
        },
    )
    assert response.status_code == 200
    assert (
        "already exists" in response.content.decode()
        or "too short" in response.content.decode()
    )

    response = client.post(
        reverse("accounts:user_edit", args=[manager.pk]),
        {
            "email": manager.email,
            "role": Role.MANAGER,
            "managed_areas": [finance_area.pk],
            "is_active": "on",
            "password1": "",
            "password2": "",
        },
    )
    assert response.status_code == 303
    manager.refresh_from_db()
    assert manager.role == Role.MANAGER
    assert manager.area is None
    assert set(manager.managed_areas.values_list("area_id", flat=True)) == {
        finance_area.pk
    }


def test_admin_user_view_rejects_self_role_change(client, admin_user, area):
    client.force_login(admin_user)
    response = client.post(
        reverse("accounts:user_edit", args=[admin_user.pk]),
        {
            "email": admin_user.email,
            "role": Role.STANDARD_USER,
            "area": area.pk,
            "is_active": "on",
            "password1": "",
            "password2": "",
        },
    )
    assert response.status_code == 200
    assert "cannot change your own role" in response.content.decode()
    admin_user.refresh_from_db()
    assert admin_user.role == Role.ADMINISTRATOR


def test_create_form_requires_matching_strong_passwords(area):
    form = UserCreateForm(
        {
            "email": "form@example.test",
            "role": Role.STANDARD_USER,
            "area": area.pk,
            "is_active": True,
            "password1": "short",
            "password2": "short",
        }
    )
    assert not form.is_valid()
    assert "password2" in form.errors

    form = UserCreateForm(
        {
            "email": "form@example.test",
            "role": Role.STANDARD_USER,
            "area": area.pk,
            "is_active": True,
            "password1": PASSWORD,
            "password2": "Different-Correct-Horse-42!",
        }
    )
    assert not form.is_valid()
    assert "did not match" in str(form.errors["password2"])
