from django.db.models import Q

from accounts.models import Role, User
from audit.models import AuditEvent
from documents.models import FileRecord
from organization.models import ManagerArea


class AuthorizationService:
    def _current_user(self, user):
        if user is None or not getattr(user, "is_authenticated", False):
            return None
        if getattr(user, "pk", None) is None:
            return None
        return (
            User.objects.select_related("area")
            .filter(pk=user.pk, is_active=True)
            .first()
        )

    def _current_file(self, file_record):
        if file_record is None or getattr(file_record, "pk", None) is None:
            return None
        return (
            FileRecord.objects.select_related("owner")
            .filter(pk=file_record.pk, deleted_at__isnull=True)
            .first()
        )

    def can_upload(self, user):
        current = self._current_user(user)
        if current is None:
            return False
        if current.role in (Role.STANDARD_USER, Role.AREA_MANAGER):
            return bool(current.area_id and current.area.is_active)
        return current.role in (Role.MANAGER, Role.ADMINISTRATOR)

    def allowed_file_queryset(self, user):
        current = self._current_user(user)
        files = FileRecord.objects.filter(deleted_at__isnull=True)
        if current is None:
            return files.none()
        if current.role == Role.ADMINISTRATOR:
            return files
        if current.role == Role.STANDARD_USER:
            return files.filter(owner=current)
        if current.role == Role.AREA_MANAGER:
            return files.filter(
                Q(owner=current)
                | Q(owner__role=Role.STANDARD_USER, area_at_upload_id=current.area_id)
            )
        if current.role == Role.MANAGER:
            managed_area_ids = ManagerArea.objects.filter(manager=current).values_list(
                "area_id", flat=True
            )
            return files.filter(
                Q(owner=current) | Q(area_at_upload_id__in=managed_area_ids)
            )
        return files.none()

    def can_view_file(self, user, file_record):
        current = self._current_user(user)
        current_file = self._current_file(file_record)
        if current is None or current_file is None:
            return False
        if current_file.owner_id == current.id:
            return True
        if current.role == Role.ADMINISTRATOR:
            return True
        if current.role == Role.STANDARD_USER:
            return False
        if current.role == Role.AREA_MANAGER:
            return bool(
                current_file.area_at_upload_id == current.area_id
                and current_file.owner.role == Role.STANDARD_USER
            )
        if current.role == Role.MANAGER:
            return ManagerArea.objects.filter(
                manager=current, area_id=current_file.area_at_upload_id
            ).exists()
        return False

    def can_download_file(self, user, file_record):
        return self.can_view_file(user, file_record)

    def can_delete_file(self, user, file_record):
        current = self._current_user(user)
        current_file = self._current_file(file_record)
        if current is None or current_file is None:
            return False
        if current_file.owner_id == current.id:
            return True
        if current.role == Role.ADMINISTRATOR:
            return True
        if current.role in (Role.STANDARD_USER, Role.AREA_MANAGER):
            return False
        if current.role == Role.MANAGER:
            return ManagerArea.objects.filter(
                manager=current, area_id=current_file.area_at_upload_id
            ).exists()
        return False

    def can_view_audit(self, user):
        current = self._current_user(user)
        return current is not None and current.role in (
            Role.MANAGER,
            Role.ADMINISTRATOR,
        )

    def allowed_audit_queryset(self, user):
        current = self._current_user(user)
        events = AuditEvent.objects.all()
        if current is None:
            return events.none()
        if current.role == Role.ADMINISTRATOR:
            return events
        if current.role != Role.MANAGER:
            return events.none()
        managed_area_ids = ManagerArea.objects.filter(manager=current).values_list(
            "area_id", flat=True
        )
        return events.filter(
            Q(actor_user=current) | Q(actor_area_id_snapshot__in=managed_area_ids)
        )

    def can_manage_users(self, user):
        current = self._current_user(user)
        return current is not None and current.role == Role.ADMINISTRATOR

    def can_manage_areas(self, user):
        current = self._current_user(user)
        return current is not None and current.role == Role.ADMINISTRATOR
