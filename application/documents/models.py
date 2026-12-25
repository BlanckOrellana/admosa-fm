import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

MAX_FILE_SIZE = 20 * 1024 * 1024
STORED_FILE_MIME_TYPES = (
    "application/pdf",
    "image/png",
    "image/jpeg",
)


class FileRecordQuerySet(models.QuerySet):
    def active(self):
        return self.filter(deleted_at__isnull=True)

    def deleted(self):
        return self.filter(deleted_at__isnull=False)


class FileRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="file_records",
    )
    area_at_upload = models.ForeignKey(
        "organization.Area",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="file_records",
    )
    original_filename = models.CharField(max_length=255)
    s3_object_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deleted_file_records",
    )

    objects = FileRecordQuerySet.as_manager()

    class Meta:
        ordering = ["-uploaded_at", "-id"]
        indexes = [
            models.Index(
                fields=["owner", "uploaded_at"], name="documents_file_owner_idx"
            ),
            models.Index(
                fields=["area_at_upload", "uploaded_at"],
                name="documents_file_area_idx",
            ),
            models.Index(
                fields=["deleted_at", "uploaded_at"],
                name="documents_file_active_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(size_bytes__gt=0) & Q(size_bytes__lte=MAX_FILE_SIZE),
                name="documents_file_size_in_range",
            ),
            models.CheckConstraint(
                condition=Q(content_type__in=STORED_FILE_MIME_TYPES),
                name="documents_file_content_type_allowed",
            ),
            models.CheckConstraint(
                condition=Q(original_filename__gt=""),
                name="documents_file_filename_nonempty",
            ),
            models.CheckConstraint(
                condition=Q(s3_object_key__gt=""),
                name="documents_file_object_key_nonempty",
            ),
            models.CheckConstraint(
                condition=(
                    Q(deleted_at__isnull=True, deleted_by__isnull=True)
                    | Q(deleted_at__isnull=False, deleted_by__isnull=False)
                ),
                name="documents_file_deletion_consistent",
            ),
        ]

    def __str__(self):
        return f"{self.original_filename} ({self.id})"

    @property
    def is_deleted(self):
        return self.deleted_at is not None
