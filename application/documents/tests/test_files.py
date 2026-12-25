import logging
import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role
from audit.models import AuditEvent
from documents.models import FileRecord
from documents.services import FilePermissionDenied, FileService, UploadValidationError
from documents.storage import StorageError, StorageService

pytestmark = pytest.mark.django_db


def upload(
    client, name="report.pdf", content=b"%PDF-1.7\nbody", content_type="application/pdf"
):
    return client.post(
        reverse("documents:file_upload"),
        {"file": SimpleUploadedFile(name, content, content_type=content_type)},
    )


def make_record(owner, area=None, name="file.pdf", deleted=False):
    return FileRecord.objects.create(
        owner=owner,
        area_at_upload=area,
        original_filename=name,
        s3_object_key=f"objects/2026/01/{uuid.uuid4()}",
        content_type="application/pdf",
        size_bytes=128,
        deleted_at=timezone.now() if deleted else None,
        deleted_by=owner if deleted else None,
    )


@pytest.mark.parametrize(
    "name,content,content_type",
    [
        ("report.pdf", b"%PDF-1.7\nbody", "application/pdf"),
        ("image.png", b"\x89PNG\r\n\x1a\nbody", "image/png"),
        ("photo.jpg", b"\xff\xd8\xff\xe0body", "image/jpeg"),
        ("photo.jpeg", b"\xff\xd8\xff\xe0body", "image/jpeg"),
        ("UPPER.PDF", b"%PDF-1.4\nbody", "application/pdf"),
    ],
)
def test_valid_uploads_are_stored_transactionally(
    client, standard_user, area, s3_bucket, name, content, content_type
):
    client.force_login(standard_user)
    response = upload(client, name, content, content_type)
    assert response.status_code == 303
    assert response["Location"] == reverse("documents:file_list")
    record = FileRecord.objects.get()
    assert record.owner == standard_user
    assert record.area_at_upload == area
    assert record.original_filename == name
    assert record.content_type == content_type
    assert record.size_bytes == len(content)
    assert str(record.id) in record.s3_object_key
    assert standard_user.email not in record.s3_object_key
    assert name not in record.s3_object_key
    assert record.s3_object_key.startswith("objects/")
    stored = s3_bucket.get_object(Bucket="admosa-test-bucket", Key=record.s3_object_key)
    assert stored["Body"].read() == content
    assert stored["ServerSideEncryption"] == "AES256"
    event = AuditEvent.objects.get(action_type=AuditEvent.ActionType.FILE_UPLOAD)
    assert event.actor_user == standard_user
    assert event.target_file_id == record.id
    assert event.file_name_snapshot == name
    assert event.outcome == AuditEvent.Outcome.SUCCESS
    assert record.s3_object_key not in response.content.decode()


@pytest.mark.parametrize(
    "name,content,content_type",
    [
        ("notes.txt", b"%PDF-1.7\nbody", "application/pdf"),
        ("report.pdf", b"%PDF-1.7\nbody", "image/png"),
        ("report.pdf", b"not-a-pdf", "application/pdf"),
        ("image.png", b"\x89PNG\r\n\x1a\x00", "image/png"),
        ("photo.jpg", b"\xff\xd8\x00body", "image/jpeg"),
        ("empty.pdf", b"", "application/pdf"),
    ],
)
def test_invalid_uploads_are_rejected_without_storage_or_audit(
    client, standard_user, s3_bucket, name, content, content_type
):
    client.force_login(standard_user)
    response = upload(client, name, content, content_type)
    assert response.status_code == 200
    assert "could not be uploaded" in response.content.decode()
    assert FileRecord.objects.count() == 0
    assert AuditEvent.objects.count() == 0
    assert (
        s3_bucket.list_objects_v2(Bucket="admosa-test-bucket").get("KeyCount", 0) == 0
    )


def test_upload_service_rejects_control_characters_in_filename():
    bad = SimpleUploadedFile(
        "bad\x7fname.pdf", b"%PDF-1.7\nbody", content_type="application/pdf"
    )
    with pytest.raises(UploadValidationError):
        FileService().validate_upload(bad)


def test_upload_rejects_oversized_and_missing_or_multiple_files(
    client, standard_user, s3_bucket
):
    client.force_login(standard_user)
    oversized = SimpleUploadedFile(
        "big.pdf", b"%PDF-" + b"x" * (20 * 1024 * 1024), content_type="application/pdf"
    )
    response = client.post(reverse("documents:file_upload"), {"file": oversized})
    assert response.status_code == 200
    assert FileRecord.objects.count() == 0

    response = client.post(reverse("documents:file_upload"), {})
    assert response.status_code == 200
    assert "This field is required" in response.content.decode()

    response = client.post(
        reverse("documents:file_upload"),
        {
            "file": [
                SimpleUploadedFile(
                    "a.pdf", b"%PDF-1.7", content_type="application/pdf"
                ),
                SimpleUploadedFile(
                    "b.pdf", b"%PDF-1.7", content_type="application/pdf"
                ),
            ]
        },
    )
    assert response.status_code == 200
    assert "exactly one file" in response.content.decode()
    assert FileRecord.objects.count() == 0
    assert AuditEvent.objects.count() == 0


def test_filename_normalization_and_header_injection_rejected(
    client, standard_user, s3_bucket
):
    client.force_login(standard_user)
    response = upload(
        client,
        "  re\u0301sume\u0301.pdf  ",
        b"%PDF-1.7\nbody",
        "application/pdf",
    )
    assert response.status_code == 303
    assert FileRecord.objects.get().original_filename == "résumé.pdf"

    response = upload(client, "bad\r\nname.pdf", b"%PDF-1.7\nbody", "application/pdf")
    assert response.status_code == 200
    assert FileRecord.objects.count() == 1


def test_storage_failure_returns_generic_500_without_record_or_key_leak(
    client, standard_user, s3_bucket, monkeypatch, caplog
):
    client.force_login(standard_user)
    caplog.set_level(logging.WARNING)

    def fail_put(self, **kwargs):
        raise StorageError("secret-key-and-bucket-detail")

    monkeypatch.setattr(StorageService, "put_object", fail_put)
    response = upload(client)
    assert response.status_code == 500
    body = response.content.decode()
    assert "Something went wrong" in body
    assert "secret-key-and-bucket-detail" not in body
    assert FileRecord.objects.count() == 0
    assert AuditEvent.objects.count() == 0
    assert "secret-key-and-bucket-detail" not in caplog.text
    assert (
        s3_bucket.list_objects_v2(Bucket="admosa-test-bucket").get("KeyCount", 0) == 0
    )


def test_database_failure_after_s3_upload_logs_orphan_without_key(
    client, standard_user, s3_bucket, monkeypatch, caplog
):
    from audit.services import AuditService

    client.force_login(standard_user)
    caplog.set_level(logging.ERROR)

    def fail_audit(self, *args, **kwargs):
        raise RuntimeError("database failure with bucket admosa-test-bucket")

    monkeypatch.setattr(AuditService, "file_uploaded", fail_audit)
    response = upload(client)
    assert response.status_code == 500
    assert FileRecord.objects.count() == 0
    assert AuditEvent.objects.count() == 0
    objects = s3_bucket.list_objects_v2(Bucket="admosa-test-bucket")
    assert objects["KeyCount"] == 1
    key = objects["Contents"][0]["Key"]
    assert key not in response.content.decode()
    assert key not in caplog.text
    assert "admosa-test-bucket" not in caplog.text
    assert any(
        getattr(record, "orphan_object_created", False) is True
        for record in caplog.records
    )
    assert "database failure" not in response.content.decode()


def test_manager_upload_note_and_permission_for_inactive_area(
    client, admin_user, manager, standard_user, area, s3_bucket
):
    client.force_login(manager)
    response = client.get(reverse("documents:file_upload"))
    assert response.status_code == 200
    assert "No area (manager/administrator)" in response.content.decode()

    client.force_login(standard_user)
    area.is_active = False
    area.save(update_fields=["is_active", "updated_at"])
    assert client.get(reverse("documents:file_upload")).status_code == 403
    assert upload(client).status_code == 403
    with pytest.raises(FilePermissionDenied):
        FileService().upload(
            type(
                "Request",
                (),
                {
                    "FILES": {},
                    "META": {"REMOTE_ADDR": "127.0.0.1"},
                    "headers": {},
                    "request_id": None,
                },
            )(),
            standard_user,
            uploaded_file=SimpleUploadedFile(
                "x.pdf", b"%PDF-1.7", content_type="application/pdf"
            ),
        )


def test_file_list_scope_search_order_pagination_and_htmx(
    client, standard_user, area_manager, area
):
    own_old = make_record(standard_user, area, "Alpha report.pdf")
    own_new = make_record(standard_user, area, "beta REPORT.pdf")
    other = make_record(area_manager, area, "other.pdf")
    deleted = make_record(standard_user, area, "deleted.pdf", deleted=True)
    for index in range(21):
        make_record(standard_user, area, f"bulk {index:02d}.pdf")

    client.force_login(standard_user)
    response = client.get(reverse("documents:file_list"))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Files" in content
    assert "Search by filename" in content
    assert "bulk 20.pdf" in content
    assert "bulk 00.pdf" not in content
    assert own_new.original_filename not in content
    assert other.original_filename not in content
    assert deleted.original_filename not in content
    assert "HX-Request" in response["Vary"]

    response = client.get(reverse("documents:file_list"), {"page": 2})
    assert response.status_code == 200
    content = response.content.decode()
    assert "bulk 00.pdf" in content
    assert own_new.original_filename in content
    assert other.original_filename not in content
    assert deleted.original_filename not in content

    response = client.get(reverse("documents:file_list"), {"q": "report"})
    content = response.content.decode()
    assert "report" in content.lower()
    assert own_old.original_filename in content
    assert own_new.original_filename in content
    assert "bulk 00.pdf" not in content
    assert content.count(reverse("documents:file_download", args=[own_old.id])) == 1

    response = client.get(
        reverse("documents:file_list"),
        {"q": "report"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    fragment = response.content.decode()
    assert "<html" not in fragment
    assert own_old.original_filename in fragment
    assert "HX-Request" in response["Vary"]


def test_standard_user_file_rows_show_no_delete_for_others(
    client, area_manager, standard_user, area
):
    own = make_record(area_manager, area, "colleague.pdf")
    standard = make_record(standard_user, area, "mine.pdf")
    client.force_login(standard_user)
    content = client.get(reverse("documents:file_list")).content.decode()
    assert standard.original_filename in content
    assert own.original_filename not in content
    assert reverse("documents:file_download", args=[standard.id]) in content
    assert reverse("documents:file_delete", args=[standard.id]) in content


def test_download_streams_file_with_safe_headers_and_audit(
    client, uploaded_pdf, s3_bucket
):
    client.force_login(uploaded_pdf.owner)
    response = client.get(reverse("documents:file_download", args=[uploaded_pdf.id]))
    assert response.status_code == 200
    body = b"".join(response.streaming_content)
    assert body.startswith(b"%PDF-1.7")
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Length"] == str(uploaded_pdf.size_bytes)
    assert response["X-Content-Type-Options"] == "nosniff"
    disposition = response["Content-Disposition"]
    assert disposition.startswith("attachment;")
    assert "report.pdf" in disposition
    assert uploaded_pdf.s3_object_key not in str(response.headers)
    audit = AuditEvent.objects.filter(
        action_type=AuditEvent.ActionType.FILE_DOWNLOAD
    ).get()
    assert audit.target_file_id == uploaded_pdf.id
    assert audit.actor_user == uploaded_pdf.owner
    assert audit.file_name_snapshot == "report.pdf"


def test_download_denials_audit_existing_but_not_unknown(
    client, uploaded_pdf, make_user, finance_area, s3_bucket
):
    owner = uploaded_pdf.owner
    finance_manager = make_user(
        "finance.am@example.test", Role.AREA_MANAGER, finance_area
    )
    client.force_login(finance_manager)
    response = client.get(reverse("documents:file_download", args=[uploaded_pdf.id]))
    assert response.status_code == 404
    denial = AuditEvent.objects.get(
        action_type=AuditEvent.ActionType.DENIED_FILE_DOWNLOAD
    )
    assert denial.reason_code == "OUT_OF_SCOPE"
    assert denial.outcome == AuditEvent.Outcome.DENIED
    assert denial.target_file_id == uploaded_pdf.id

    uploaded_pdf.deleted_at = timezone.now()
    uploaded_pdf.deleted_by = owner
    uploaded_pdf.save(update_fields=["deleted_at", "deleted_by"])

    client.force_login(owner)
    response = client.get(reverse("documents:file_download", args=[uploaded_pdf.id]))
    assert response.status_code == 404
    deleted_denial = AuditEvent.objects.filter(
        action_type=AuditEvent.ActionType.DENIED_FILE_DOWNLOAD,
        reason_code="FILE_DELETED",
    )
    assert deleted_denial.count() == 1

    before = AuditEvent.objects.count()
    response = client.get(reverse("documents:file_download", args=[uuid.uuid4()]))
    assert response.status_code == 404
    assert AuditEvent.objects.count() == before


def test_download_missing_storage_object_returns_generic_500_without_success_audit(
    client, uploaded_pdf, s3_bucket
):
    s3_bucket.delete_object(Bucket="admosa-test-bucket", Key=uploaded_pdf.s3_object_key)
    client.force_login(uploaded_pdf.owner)
    response = client.get(reverse("documents:file_download", args=[uploaded_pdf.id]))
    assert response.status_code == 500
    body = response.content.decode()
    assert "Something went wrong" in body
    assert uploaded_pdf.s3_object_key not in body
    assert "admosa-test-bucket" not in body
    assert not AuditEvent.objects.filter(
        action_type=AuditEvent.ActionType.FILE_DOWNLOAD
    ).exists()


def test_logical_delete_updates_metadata_keeps_object_and_audits(
    client, uploaded_pdf, s3_bucket
):
    client.force_login(uploaded_pdf.owner)
    response = client.post(reverse("documents:file_delete", args=[uploaded_pdf.id]))
    assert response.status_code == 303
    assert response["Location"] == reverse("documents:file_list")
    uploaded_pdf.refresh_from_db()
    assert uploaded_pdf.deleted_at is not None
    assert uploaded_pdf.deleted_by == uploaded_pdf.owner
    s3_bucket.head_object(Bucket="admosa-test-bucket", Key=uploaded_pdf.s3_object_key)
    event = AuditEvent.objects.get(action_type=AuditEvent.ActionType.FILE_DELETE)
    assert event.target_file_id == uploaded_pdf.id
    assert event.file_name_snapshot == "report.pdf"
    assert event.actor_user == uploaded_pdf.owner

    assert (
        client.get(
            reverse("documents:file_download", args=[uploaded_pdf.id])
        ).status_code
        == 404
    )
    assert (
        uploaded_pdf.original_filename
        not in client.get(reverse("documents:file_list")).content.decode()
    )

    response = client.post(reverse("documents:file_delete", args=[uploaded_pdf.id]))
    assert response.status_code == 404
    assert AuditEvent.objects.filter(
        action_type=AuditEvent.ActionType.DENIED_FILE_DELETE,
        reason_code="FILE_DELETED",
    ).exists()


def test_delete_scope_and_unknown_uuid(
    client, uploaded_pdf, area_manager, area, manager, admin_user, s3_bucket
):
    owner = uploaded_pdf.owner
    before = AuditEvent.objects.count()
    client.force_login(area_manager)
    response = client.post(reverse("documents:file_delete", args=[uploaded_pdf.id]))
    assert response.status_code == 404
    assert (
        AuditEvent.objects.filter(
            action_type=AuditEvent.ActionType.DENIED_FILE_DELETE,
            reason_code="OUT_OF_SCOPE",
        ).count()
        == 1
    )
    uploaded_pdf.refresh_from_db()
    assert uploaded_pdf.deleted_at is None

    client.force_login(manager)
    response = client.post(reverse("documents:file_delete", args=[uploaded_pdf.id]))
    assert response.status_code == 303
    uploaded_pdf.refresh_from_db()
    assert uploaded_pdf.deleted_by == manager

    other = make_record(owner, area, "other.pdf")
    client.force_login(admin_user)
    response = client.post(reverse("documents:file_delete", args=[other.id]))
    assert response.status_code == 303

    before = AuditEvent.objects.count()
    response = client.post(reverse("documents:file_delete", args=[uuid.uuid4()]))
    assert response.status_code == 404
    assert AuditEvent.objects.count() == before


def test_file_endpoints_reject_wrong_methods(client, standard_user, uploaded_pdf):
    client.force_login(standard_user)
    assert client.post(reverse("documents:file_list")).status_code == 405
    assert (
        client.post(
            reverse("documents:file_download", args=[uploaded_pdf.id])
        ).status_code
        == 405
    )
    assert (
        client.get(reverse("documents:file_delete", args=[uploaded_pdf.id])).status_code
        == 405
    )


def test_file_list_flags_cannot_override_authorization(
    client, standard_user, area, area_manager
):
    other = make_record(area_manager, area, "other.pdf")
    client.force_login(standard_user)
    assert (
        reverse("documents:file_download", args=[other.id])
        not in client.get(reverse("documents:file_list")).content.decode()
    )
    assert (
        client.get(reverse("documents:file_download", args=[other.id])).status_code
        == 404
    )


def test_manager_created_file_private_to_owner_and_admin(
    client, manager, admin_user, standard_user, s3_bucket
):
    client.force_login(manager)
    response = upload(client)
    assert response.status_code == 303
    record = FileRecord.objects.get()
    assert record.area_at_upload is None

    client.force_login(admin_user)
    assert (
        client.get(reverse("documents:file_download", args=[record.id])).status_code
        == 200
    )

    client.force_login(standard_user)
    assert (
        client.get(reverse("documents:file_download", args=[record.id])).status_code
        == 404
    )
    assert (
        record.original_filename
        not in client.get(reverse("documents:file_list")).content.decode()
    )
