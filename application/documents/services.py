import logging
import os
import unicodedata
from dataclasses import dataclass

from django.db import transaction
from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.utils.translation import gettext

from audit.services import AuditService
from core.authorization import AuthorizationService
from documents.models import (
    MAX_FILE_SIZE,
    STORED_FILE_MIME_TYPES,
    FileRecord,
)
from documents.storage import (
    StorageError,
    StorageObjectNotFound,
    StorageService,
    build_object_key,
)

logger = logging.getLogger(__name__)

MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
MAGIC_HEADERS = {
    "application/pdf": b"%PDF-",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
}


class UploadValidationError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


class FileOperationError(Exception):
    pass


class FilePermissionDenied(Exception):
    pass


@dataclass
class ValidatedUpload:
    filename: str
    content_type: str
    size: int
    uploaded_file: object


class FileService:
    def __init__(self, storage=None):
        self.storage = storage or StorageService()
        self.audit = AuditService()
        self.authorization = AuthorizationService()

    def validate_request_files(self, files):
        uploads = files.getlist("file") if hasattr(files, "getlist") else []
        if len(uploads) != 1:
            raise UploadValidationError(gettext("Select exactly one file to upload."))
        return uploads[0]

    def validate_upload(self, uploaded_file):
        filename = unicodedata.normalize("NFC", uploaded_file.name or "").strip()
        if not filename:
            raise UploadValidationError(gettext("A filename is required."))
        if len(filename) > 255:
            raise UploadValidationError(
                gettext("The filename must be 255 characters or fewer.")
            )
        if (
            "/" in filename
            or "\\" in filename
            or os.path.basename(filename) != filename
        ):
            raise UploadValidationError(
                gettext("The filename must not contain a path.")
            )
        if any(ord(char) < 32 or ord(char) == 127 for char in filename):
            raise UploadValidationError(
                gettext("The filename contains control characters.")
            )

        extension = os.path.splitext(filename)[1].lower()
        if extension not in MIME_BY_EXTENSION:
            raise UploadValidationError(
                gettext("Only PDF, PNG, and JPEG files are allowed.")
            )
        content_type = (
            (uploaded_file.content_type or "").split(";", 1)[0].strip().lower()
        )
        expected_mime = MIME_BY_EXTENSION[extension]
        if content_type != expected_mime:
            raise UploadValidationError(
                gettext("The declared file type does not match the extension.")
            )
        if content_type not in STORED_FILE_MIME_TYPES:
            raise UploadValidationError(gettext("Unsupported file type."))

        size = uploaded_file.size
        if size <= 0:
            raise UploadValidationError(gettext("Empty files cannot be uploaded."))
        if size > MAX_FILE_SIZE:
            raise UploadValidationError(gettext("Files must be 20 MB or smaller."))

        try:
            uploaded_file.seek(0)
            header = uploaded_file.read(16)
        except (OSError, ValueError):
            raise UploadValidationError(
                gettext("The file could not be read.")
            ) from None
        if not header.startswith(MAGIC_HEADERS[content_type]):
            raise UploadValidationError(
                gettext("The file contents do not match the declared type.")
            )
        try:
            uploaded_file.seek(0)
        except (OSError, ValueError):
            raise UploadValidationError(
                gettext("The file could not be read.")
            ) from None
        return ValidatedUpload(
            filename=filename,
            content_type=content_type,
            size=size,
            uploaded_file=uploaded_file,
        )

    def upload(self, request, user, uploaded_file=None):
        if not self.authorization.can_upload(user):
            raise FilePermissionDenied
        if uploaded_file is None:
            uploaded_file = self.validate_request_files(request.FILES)
        validated = self.validate_upload(uploaded_file)

        file_id = FileRecord._meta.get_field("id").default()
        object_key = build_object_key(file_id, timezone.now())
        try:
            validated.uploaded_file.seek(0)
            self.storage.put_object(
                fileobj=validated.uploaded_file,
                object_key=object_key,
                content_type=validated.content_type,
                content_length=validated.size,
            )
        except StorageError:
            raise FileOperationError(gettext("The file could not be stored.")) from None
        except (OSError, ValueError):
            raise FileOperationError(gettext("The file could not be read.")) from None

        try:
            with transaction.atomic():
                current_user = user.__class__.objects.select_related("area").get(
                    pk=user.pk
                )
                area_at_upload = (
                    current_user.area
                    if current_user.role in ("STANDARD_USER", "AREA_MANAGER")
                    else None
                )
                file_record = FileRecord.objects.create(
                    id=file_id,
                    owner=current_user,
                    area_at_upload=area_at_upload,
                    original_filename=validated.filename,
                    s3_object_key=object_key,
                    content_type=validated.content_type,
                    size_bytes=validated.size,
                )
                self.audit.file_uploaded(request, current_user, file_record)
        except Exception:
            logger.error(
                "upload_transaction_failed",
                extra={
                    "operation": "file_upload",
                    "orphan_object_created": True,
                    "exception_class": "UploadTransactionError",
                },
            )
            raise FileOperationError(
                gettext("The file record could not be saved.")
            ) from None
        return file_record

    def download(self, request, user, file_id):
        file_record = (
            FileRecord.objects.select_related("owner", "area_at_upload")
            .filter(pk=file_id)
            .first()
        )
        if file_record is None:
            return None
        if file_record.deleted_at is not None:
            self.audit.denied_file_download(request, user, file_record, "FILE_DELETED")
            return None
        if not self.authorization.can_download_file(user, file_record):
            self.audit.denied_file_download(request, user, file_record, "OUT_OF_SCOPE")
            return None

        try:
            storage_response = self.storage.get_object(file_record.s3_object_key)
        except StorageObjectNotFound:
            logger.error(
                "stored_file_missing",
                extra={"operation": "file_download"},
            )
            raise FileOperationError(gettext("The file is unavailable.")) from None
        except StorageError:
            raise FileOperationError(gettext("The file is unavailable.")) from None

        body = storage_response.get("Body")
        try:
            content_length = int(storage_response.get("ContentLength"))
        except (TypeError, ValueError):
            content_length = None
        if content_length != file_record.size_bytes:
            if body is not None:
                body.close()
            logger.error(
                "stored_file_size_mismatch",
                extra={"operation": "file_download"},
            )
            raise FileOperationError(gettext("The file is unavailable."))

        try:
            self.audit.file_downloaded(request, user, file_record)
        except Exception:
            if body is not None:
                body.close()
            raise FileOperationError(
                gettext("The file could not be downloaded.")
            ) from None

        def chunk_iterator():
            try:
                yield from body.iter_chunks(chunk_size=64 * 1024)
            finally:
                body.close()

        response = StreamingHttpResponse(
            chunk_iterator(),
            content_type=file_record.content_type,
        )
        response["Content-Length"] = str(file_record.size_bytes)
        response["Content-Disposition"] = content_disposition_header(
            True, file_record.original_filename
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response

    def delete(self, request, user, file_id):
        file_record = FileRecord.objects.filter(pk=file_id).first()
        if file_record is None:
            return False
        if file_record.deleted_at is not None:
            self.audit.denied_file_delete(request, user, file_record, "FILE_DELETED")
            return False
        if not self.authorization.can_delete_file(user, file_record):
            self.audit.denied_file_delete(request, user, file_record, "OUT_OF_SCOPE")
            return False

        try:
            with transaction.atomic():
                locked = FileRecord.objects.select_for_update().get(pk=file_id)
                if locked.deleted_at is not None:
                    denial_reason = "FILE_DELETED"
                    raise _DeleteRaceDenied(denial_reason)
                if not self.authorization.can_delete_file(user, locked):
                    raise _DeleteRaceDenied("OUT_OF_SCOPE")
                locked.deleted_at = timezone.now()
                locked.deleted_by = user.__class__.objects.get(pk=user.pk)
                locked.save(update_fields=["deleted_at", "deleted_by"])
                self.audit.file_deleted(request, user, locked)
        except _DeleteRaceDenied as exc:
            self.audit.denied_file_delete(request, user, file_record, exc.reason)
            return False
        except Exception:
            logger.error(
                "file_delete_failed",
                extra={"operation": "file_delete"},
            )
            raise FileOperationError(
                gettext("The file could not be deleted.")
            ) from None
        return True


class _DeleteRaceDenied(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason
