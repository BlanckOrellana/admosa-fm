from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext

from accounts.models import Role, User
from organization.models import Area


class AreaAdministrationError(Exception):
    pass


class AreaDeactivationBlocked(AreaAdministrationError):
    pass


class AreaAdministrationService:
    def active_home_user_count(self, area):
        return User.objects.filter(
            area=area,
            is_active=True,
            role__in=[Role.STANDARD_USER, Role.AREA_MANAGER],
        ).count()

    def _validate_unique_name(self, name, exclude_pk=None):
        query = Area.objects.filter(name__iexact=name)
        if exclude_pk is not None:
            query = query.exclude(pk=exclude_pk)
        if query.exists():
            raise AreaAdministrationError(
                gettext("An area with this name already exists.")
            )

    @transaction.atomic
    def create_area(self, name, is_active=True):
        name = name.strip()
        self._validate_unique_name(name)
        area = Area(name=name, is_active=is_active)
        area.full_clean()
        area.save()
        return area

    @transaction.atomic
    def update_area(self, area, name, is_active):
        locked_area = Area.objects.select_for_update().get(pk=area.pk)
        name = name.strip()
        self._validate_unique_name(name, exclude_pk=locked_area.pk)
        if (
            locked_area.is_active
            and not is_active
            and self.active_home_user_count(locked_area) > 0
        ):
            raise AreaDeactivationBlocked(
                gettext(
                    "An area with active standard users or area managers "
                    "cannot be deactivated."
                )
            )
        locked_area.name = name
        locked_area.is_active = is_active
        locked_area.full_clean()
        locked_area.save()
        return locked_area

    def manager_assignment_count(self, area):
        from organization.models import ManagerArea

        return ManagerArea.objects.filter(area=area).count()

    def areas_with_counts(self):
        from django.db.models import Count

        return Area.objects.annotate(
            active_home_user_count=Count(
                "users",
                filter=Q(
                    users__is_active=True,
                    users__role__in=[Role.STANDARD_USER, Role.AREA_MANAGER],
                ),
                distinct=True,
            ),
            manager_assignment_count=Count("manager_assignments", distinct=True),
        )
