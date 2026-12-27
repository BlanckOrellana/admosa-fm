from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy


class ImmutableAuditError(TypeError):
    pass


class AuditEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableAuditError("Audit events are append-only.")

    def delete(self):
        raise ImmutableAuditError("Audit events are append-only.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ImmutableAuditError("Audit events are append-only.")


class AuditEvent(models.Model):
    class ActionType(models.TextChoices):
        LOGIN_SUCCESS = "LOGIN_SUCCESS", gettext_lazy("Login success")
        LOGIN_FAILURE = "LOGIN_FAILURE", gettext_lazy("Login failure")
        LOGOUT = "LOGOUT", gettext_lazy("Logout")
        FILE_UPLOAD = "FILE_UPLOAD", gettext_lazy("File upload")
        FILE_DOWNLOAD = "FILE_DOWNLOAD", gettext_lazy("File download")
        FILE_DELETE = "FILE_DELETE", gettext_lazy("File delete")
        DENIED_FILE_DOWNLOAD = (
            "DENIED_FILE_DOWNLOAD",
            gettext_lazy("Denied file download"),
        )
        DENIED_FILE_DELETE = "DENIED_FILE_DELETE", gettext_lazy("Denied file delete")

    class Outcome(models.TextChoices):
        SUCCESS = "SUCCESS", gettext_lazy("Success")
        FAILURE = "FAILURE", gettext_lazy("Failure")
        DENIED = "DENIED", gettext_lazy("Denied")

    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)
    action_type = models.CharField(max_length=32, choices=ActionType.choices)
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    reason_code = models.CharField(max_length=64, blank=True, default="")
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    actor_email_snapshot = models.CharField(max_length=254, blank=True, default="")
    actor_area_id_snapshot = models.BigIntegerField(null=True, blank=True)
    actor_area_name_snapshot = models.CharField(max_length=120, blank=True, default="")
    target_file_id = models.UUIDField(null=True, blank=True)
    file_name_snapshot = models.CharField(max_length=255, blank=True, default="")
    source_ip = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.UUIDField(db_index=True)
    user_agent = models.TextField(blank=True, default="")

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        ordering = ["-occurred_at", "-id"]
        indexes = [
            models.Index(
                fields=["action_type", "occurred_at"],
                name="audit_action_occurred_idx",
            ),
            models.Index(
                fields=["actor_user", "occurred_at"],
                name="audit_actor_occurred_idx",
            ),
            models.Index(
                fields=["actor_area_id_snapshot", "occurred_at"],
                name="audit_area_occurred_idx",
            ),
            models.Index(
                fields=["target_file_id", "occurred_at"],
                name="audit_file_occurred_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableAuditError("Audit events are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableAuditError("Audit events are append-only.")
