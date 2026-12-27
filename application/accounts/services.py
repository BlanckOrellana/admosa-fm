from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext

from accounts.models import Role, User
from organization.models import Area, ManagerArea


class UserAdministrationError(Exception):
    pass


class UserAdministrationService:
    def active_administrator_count(self):
        return User.objects.filter(role=Role.ADMINISTRATOR, is_active=True).count()

    def validate_role_area(self, role, area, is_active, existing_area_id=None):
        if role in (Role.STANDARD_USER, Role.AREA_MANAGER):
            if area is None:
                raise UserAdministrationError(
                    gettext("A home area is required for this role.")
                )
            current_area = Area.objects.filter(pk=area.pk).first()
            if current_area is None:
                raise UserAdministrationError(
                    gettext("The selected area does not exist.")
                )
            area = current_area
            area_changed = existing_area_id is None or area.pk != existing_area_id
            if not area.is_active and (is_active or area_changed):
                raise UserAdministrationError(
                    gettext("Inactive areas cannot be assigned.")
                )
        elif area is not None:
            raise UserAdministrationError(
                gettext("This role must not have a home area.")
            )
        return area

    def validate_managed_areas(self, role, managed_areas, existing_area_ids):
        if role != Role.MANAGER:
            if managed_areas:
                raise UserAdministrationError(
                    gettext("Managed areas are only allowed for managers.")
                )
            return []
        if not managed_areas:
            raise UserAdministrationError(
                gettext("An active manager must have at least one managed area.")
            )
        areas_by_id = {
            current.pk: current
            for current in Area.objects.filter(
                pk__in={area.pk for area in managed_areas}
            )
        }
        if any(area.pk not in areas_by_id for area in managed_areas):
            raise UserAdministrationError(gettext("The selected area does not exist."))
        current_areas = []
        for area in managed_areas:
            current_area = areas_by_id[area.pk]
            if not current_area.is_active and current_area.pk not in existing_area_ids:
                raise UserAdministrationError(
                    gettext("Inactive areas cannot be assigned.")
                )
            current_areas.append(current_area)
        return current_areas

    def validate_guards(self, actor, target, new_role, new_is_active):
        if actor is not None and target.pk == actor.pk:
            if new_role != target.role:
                raise UserAdministrationError(
                    gettext("You cannot change your own role.")
                )
            if not new_is_active:
                raise UserAdministrationError(
                    gettext("You cannot deactivate your own account.")
                )
        was_active_admin = target.role == Role.ADMINISTRATOR and target.is_active
        becomes_inactive_or_demoted = (
            new_role != Role.ADMINISTRATOR or not new_is_active
        )
        if (
            was_active_admin
            and becomes_inactive_or_demoted
            and self.active_administrator_count() <= 1
        ):
            raise UserAdministrationError(
                gettext(
                    "The last active administrator cannot be deactivated or demoted."
                )
            )

    def _sync_managed_areas(self, user, managed_areas):
        if user.role != Role.MANAGER:
            ManagerArea.objects.filter(manager=user).delete()
            return
        desired = {area.pk for area in managed_areas}
        existing = set(
            ManagerArea.objects.filter(manager=user).values_list("area_id", flat=True)
        )
        ManagerArea.objects.filter(manager=user).exclude(area_id__in=desired).delete()
        for area_id in desired - existing:
            ManagerArea.objects.create(manager=user, area_id=area_id)

    def _validate_unique_email(self, email, exclude_pk=None):
        query = User.objects.filter(email__iexact=email)
        if exclude_pk is not None:
            query = query.exclude(pk=exclude_pk)
        if query.exists():
            raise UserAdministrationError(
                gettext("A user with this email already exists.")
            )

    @transaction.atomic
    def create_user(self, data):
        role = data["role"]
        area = data.get("area")
        is_active = data.get("is_active", True)
        managed_areas = list(data.get("managed_areas") or [])
        email = data["email"].strip().lower()
        self._validate_unique_email(email)
        area = self.validate_role_area(role, area, is_active)
        managed_areas = self.validate_managed_areas(role, managed_areas, set())
        user = User(
            email=email,
            role=role,
            area=area,
            is_active=is_active,
            is_staff=False,
            is_superuser=False,
        )
        user.set_password(data["password1"])
        user.full_clean()
        user.save()
        self._sync_managed_areas(user, managed_areas)
        return user

    @transaction.atomic
    def update_user(self, user, data, actor=None):
        locked_user = (
            User.objects.select_for_update(of=("self",))
            .select_related("area")
            .get(pk=user.pk)
        )
        role = data["role"]
        area = data.get("area")
        is_active = data.get("is_active", True)
        managed_areas = list(data.get("managed_areas") or [])
        existing_area_ids = set(
            ManagerArea.objects.filter(manager=locked_user).values_list(
                "area_id", flat=True
            )
        )
        self.validate_guards(actor, locked_user, role, is_active)
        area = self.validate_role_area(
            role, area, is_active, existing_area_id=locked_user.area_id
        )
        managed_areas = self.validate_managed_areas(
            role, managed_areas, existing_area_ids
        )
        email = data["email"].strip().lower()
        self._validate_unique_email(email, exclude_pk=locked_user.pk)
        locked_user.email = email
        locked_user.role = role
        locked_user.area = area
        locked_user.is_active = is_active
        locked_user.is_staff = False
        password = data.get("password1")
        if password:
            locked_user.set_password(password)
        locked_user.full_clean()
        locked_user.save()
        self._sync_managed_areas(locked_user, managed_areas)
        return locked_user

    def manager_area_ids(self, user):
        return set(
            ManagerArea.objects.filter(manager=user).values_list("area_id", flat=True)
        )

    def active_home_users_query(self, area):
        return User.objects.filter(
            area=area,
            is_active=True,
            role__in=[Role.STANDARD_USER, Role.AREA_MANAGER],
        )

    def available_areas_for_user(self, user=None):
        query = Area.objects.all()
        if user is not None:
            query = query.filter(
                Q(is_active=True)
                | Q(pk=user.area_id)
                | Q(manager_assignments__manager=user)
            )
        else:
            query = query.filter(is_active=True)
        return query.distinct()
