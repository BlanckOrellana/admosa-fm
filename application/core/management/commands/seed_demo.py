import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Role, User
from organization.models import Area


class Command(BaseCommand):
    help = "Idempotently seed fictitious demo areas and users."

    def handle(self, *args, **options):
        user_password = os.environ.get("DEMO_USER_PASSWORD")
        admin_password = os.environ.get("DEMO_ADMIN_PASSWORD")
        if not user_password or not admin_password:
            raise CommandError(
                "DEMO_USER_PASSWORD and DEMO_ADMIN_PASSWORD must be set."
            )

        with transaction.atomic():
            areas = {}
            for name in ("Operations", "Finance", "Research"):
                area = Area.objects.filter(name__iexact=name).first()
                if area is None:
                    area = Area.objects.create(name=name, is_active=True)
                elif not area.is_active:
                    area.is_active = True
                    area.save(update_fields=["is_active", "updated_at"])
                areas[name] = area

            self._upsert_user(
                "demo.standard@example.test",
                Role.STANDARD_USER,
                areas["Operations"],
                [],
                user_password,
            )
            self._upsert_user(
                "demo.areamanager@example.test",
                Role.AREA_MANAGER,
                areas["Operations"],
                [],
                user_password,
            )
            self._upsert_user(
                "demo.finance@example.test",
                Role.STANDARD_USER,
                areas["Finance"],
                [],
                user_password,
            )
            self._upsert_user(
                "demo.manager@example.test",
                Role.MANAGER,
                None,
                [areas["Operations"], areas["Finance"]],
                user_password,
            )
            self._upsert_user(
                "demo.admin@example.test",
                Role.ADMINISTRATOR,
                None,
                [],
                admin_password,
            )
        self.stdout.write("Demo data is ready.")

    def _upsert_user(self, email, role, area, managed_areas, password):
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User(email=email)
        user.email = email
        user.role = role
        user.area = area
        user.is_active = True
        user.is_staff = False
        user.is_superuser = False
        user.set_password(password)
        user.full_clean()
        user.save()
        user.managed_areas.all().delete()
        for managed_area in managed_areas:
            user.managed_areas.create(area=managed_area)
