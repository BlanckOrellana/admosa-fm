import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import Role, User
from core.management.commands.seed_demo import Command
from organization.models import Area, ManagerArea

pytestmark = pytest.mark.django_db

PASSWORD = "Correct-Horse-Battery-42!"
ADMIN_PASSWORD = "Another-Correct-Horse-42!"


def test_seed_demo_requires_both_passwords(monkeypatch):
    monkeypatch.delenv("DEMO_USER_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_ADMIN_PASSWORD", raising=False)
    with pytest.raises(CommandError):
        call_command("seed_demo")
    assert Area.objects.count() == 0
    assert User.objects.count() == 0


def test_seed_demo_creates_and_updates_idempotently(monkeypatch, capsys):
    monkeypatch.setenv("DEMO_USER_PASSWORD", PASSWORD)
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", ADMIN_PASSWORD)

    call_command("seed_demo")
    assert Area.objects.count() == 3
    assert User.objects.count() == 5
    assert ManagerArea.objects.count() == 2
    assert "Demo data is ready." in capsys.readouterr().out

    standard = User.objects.get(email="demo.standard@example.test")
    assert standard.role == Role.STANDARD_USER
    assert standard.area.name == "Operations"
    assert standard.check_password(PASSWORD)
    area_manager = User.objects.get(email="demo.areamanager@example.test")
    assert area_manager.role == Role.AREA_MANAGER
    assert area_manager.area.name == "Operations"
    finance = User.objects.get(email="demo.finance@example.test")
    assert finance.role == Role.STANDARD_USER
    assert finance.area.name == "Finance"
    manager = User.objects.get(email="demo.manager@example.test")
    assert manager.role == Role.MANAGER
    assert manager.area is None
    assert set(manager.managed_areas.values_list("area__name", flat=True)) == {
        "Operations",
        "Finance",
    }
    admin = User.objects.get(email="demo.admin@example.test")
    assert admin.role == Role.ADMINISTRATOR
    assert admin.area is None
    assert admin.check_password(ADMIN_PASSWORD)

    Area.objects.filter(name="Research").update(is_active=False)
    User.objects.filter(email="demo.finance@example.test").update(is_active=False)
    call_command("seed_demo")
    assert Area.objects.count() == 3
    assert User.objects.count() == 5
    assert ManagerArea.objects.count() == 2
    assert Area.objects.get(name="Research").is_active is True
    assert User.objects.get(email="demo.finance@example.test").is_active is True


def test_seed_demo_rolls_back_on_failure(monkeypatch):
    monkeypatch.setenv("DEMO_USER_PASSWORD", PASSWORD)
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", ADMIN_PASSWORD)

    def fail_upsert(self, *args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(Command, "_upsert_user", fail_upsert)
    with pytest.raises(RuntimeError, match="boom"):
        call_command("seed_demo")
    assert Area.objects.count() == 0
    assert User.objects.count() == 0
