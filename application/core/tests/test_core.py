import uuid

import pytest
from django.contrib.auth import SESSION_KEY
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from audit.models import AuditEvent, ImmutableAuditError
from core.authorization import AuthorizationService
from core.logging import get_request_id
from documents.models import FileRecord
from organization.models import Area, ManagerArea

pytestmark = pytest.mark.django_db


def make_file(owner, area=None, deleted=False, suffix=""):
    record = FileRecord.objects.create(
        owner=owner,
        area_at_upload=area,
        original_filename=f"document{suffix}.pdf",
        s3_object_key=f"objects/2026/01/{uuid.uuid4()}",
        content_type="application/pdf",
        size_bytes=128,
        deleted_at=timezone.now() if deleted else None,
        deleted_by=owner if deleted else None,
    )
    return record


def test_standard_user_file_scope(standard_user, area, area_manager):
    own = make_file(standard_user, area)
    other = make_file(area_manager, area)
    deleted = make_file(standard_user, area, deleted=True)
    auth = AuthorizationService()

    ids = set(auth.allowed_file_queryset(standard_user).values_list("id", flat=True))
    assert ids == {own.id}
    assert auth.can_view_file(standard_user, own)
    assert not auth.can_view_file(standard_user, other)
    assert not auth.can_view_file(standard_user, deleted)
    assert auth.can_delete_file(standard_user, own)
    assert not auth.can_delete_file(standard_user, deleted)
    assert auth.can_upload(standard_user)


def test_area_manager_scope_excludes_other_managers_same_area(
    area_manager, standard_user, area, finance_area
):
    own = make_file(area_manager, area)
    standard_file = make_file(standard_user, area)
    other_area_manager = User.objects.create_user(
        email="other.am@example.test",
        role=Role.AREA_MANAGER,
        area=area,
        password="Correct-Horse-Battery-42!",
    )
    colleague_file = make_file(other_area_manager, area)
    other_area = make_file(standard_user, finance_area)
    auth = AuthorizationService()

    ids = set(auth.allowed_file_queryset(area_manager).values_list("id", flat=True))
    assert ids == {own.id, standard_file.id}
    assert auth.can_download_file(area_manager, own)
    assert auth.can_download_file(area_manager, standard_file)
    assert not auth.can_download_file(area_manager, colleague_file)
    assert not auth.can_download_file(area_manager, other_area)
    assert auth.can_delete_file(area_manager, own)
    assert not auth.can_delete_file(area_manager, standard_file)


def test_manager_scope_uses_current_assignments_and_managed_file_roles(
    manager, standard_user, area_manager, area, finance_area, research_area
):
    own = make_file(manager)
    managed_standard = make_file(standard_user, area)
    managed_area_manager = make_file(area_manager, area)
    unmanaged = make_file(standard_user, research_area)
    auth = AuthorizationService()

    ids = set(auth.allowed_file_queryset(manager).values_list("id", flat=True))
    assert ids == {own.id, managed_standard.id, managed_area_manager.id}
    assert auth.can_view_file(manager, managed_standard)
    assert auth.can_view_file(manager, managed_area_manager)
    assert not auth.can_view_file(manager, unmanaged)
    assert auth.can_delete_file(manager, managed_standard)
    assert auth.can_delete_file(manager, managed_area_manager)
    assert not auth.can_delete_file(manager, unmanaged)

    ManagerArea.objects.filter(manager=manager, area=area).delete()
    assert not auth.can_view_file(manager, managed_standard)
    ManagerArea.objects.create(manager=manager, area=research_area)
    assert auth.can_view_file(manager, unmanaged)


def test_administrator_scope_and_upload(admin_user, standard_user, area, manager):
    standard_file = make_file(standard_user, area)
    manager_file = make_file(manager)
    deleted = make_file(standard_user, area, deleted=True)
    auth = AuthorizationService()

    ids = set(auth.allowed_file_queryset(admin_user).values_list("id", flat=True))
    assert ids == {standard_file.id, manager_file.id}
    assert auth.can_view_file(admin_user, standard_file)
    assert auth.can_delete_file(admin_user, standard_file)
    assert not auth.can_view_file(admin_user, deleted)
    assert auth.can_upload(admin_user)


def test_can_upload_false_for_inactive_area_or_inactive_user(
    standard_user, area_manager, area, manager, admin_user
):
    auth = AuthorizationService()
    area.is_active = False
    area.save(update_fields=["is_active", "updated_at"])
    assert not auth.can_upload(standard_user)
    assert not auth.can_upload(area_manager)
    assert auth.can_upload(manager)
    assert auth.can_upload(admin_user)

    admin_user.is_active = False
    admin_user.save(update_fields=["is_active"])
    assert not auth.can_upload(admin_user)


def test_manager_upload_has_no_area_and_is_private(
    client, manager, standard_user, area, s3_bucket
):
    client.force_login(manager)
    response = client.post(
        reverse("documents:file_upload"),
        {
            "file": SimpleUploadedFile(
                "manager.pdf", b"%PDF-1.7\nbody", content_type="application/pdf"
            )
        },
    )
    assert response.status_code == 303
    record = FileRecord.objects.get(owner=manager)
    assert record.area_at_upload is None
    assert not AuthorizationService().can_view_file(standard_user, record)

    client.force_login(
        admin_user := User.objects.create_user(
            email="admin2@example.test",
            role=Role.ADMINISTRATOR,
            password="Correct-Horse-Battery-42!",
        )
    )
    assert AuthorizationService().can_view_file(admin_user, record)


def test_audit_scope(
    standard_user, area_manager, manager, admin_user, area, finance_area, research_area
):
    actor_other_area = User.objects.create_user(
        email="finance.user@example.test",
        role=Role.STANDARD_USER,
        area=finance_area,
        password="Correct-Horse-Battery-42!",
    )
    own_event = AuditEvent.objects.create(
        action_type=AuditEvent.ActionType.LOGIN_SUCCESS,
        outcome=AuditEvent.Outcome.SUCCESS,
        actor_user=manager,
        actor_email_snapshot=manager.email,
        request_id=uuid.uuid4(),
    )
    managed_event = AuditEvent.objects.create(
        action_type=AuditEvent.ActionType.LOGIN_SUCCESS,
        outcome=AuditEvent.Outcome.SUCCESS,
        actor_user=actor_other_area,
        actor_email_snapshot=actor_other_area.email,
        actor_area_id_snapshot=area.id,
        actor_area_name_snapshot=area.name,
        request_id=uuid.uuid4(),
    )
    research_event = AuditEvent.objects.create(
        action_type=AuditEvent.ActionType.LOGIN_SUCCESS,
        outcome=AuditEvent.Outcome.SUCCESS,
        actor_user=None,
        actor_email_snapshot="",
        actor_area_id_snapshot=research_area.id,
        actor_area_name_snapshot=research_area.name,
        request_id=uuid.uuid4(),
    )
    auth = AuthorizationService()

    assert not auth.can_view_audit(standard_user)
    assert not auth.can_view_audit(area_manager)
    assert auth.can_view_audit(manager)
    assert auth.can_view_audit(admin_user)
    assert list(auth.allowed_audit_queryset(standard_user)) == []
    assert list(auth.allowed_audit_queryset(area_manager)) == []
    assert set(auth.allowed_audit_queryset(manager).values_list("id", flat=True)) == {
        own_event.id,
        managed_event.id,
    }
    assert set(
        auth.allowed_audit_queryset(admin_user).values_list("id", flat=True)
    ) == {own_event.id, managed_event.id, research_event.id}


def test_audit_model_is_append_only_and_database_trigger_blocks_mutation():
    event = AuditEvent.objects.create(
        action_type=AuditEvent.ActionType.LOGIN_SUCCESS,
        outcome=AuditEvent.Outcome.SUCCESS,
        actor_email_snapshot="user@example.test",
        request_id=uuid.uuid4(),
    )
    with pytest.raises(ImmutableAuditError):
        AuditEvent.objects.filter(pk=event.pk).update(
            outcome=AuditEvent.Outcome.FAILURE
        )
    with pytest.raises(ImmutableAuditError):
        AuditEvent.objects.filter(pk=event.pk).delete()
    with pytest.raises(ImmutableAuditError):
        event.save()
    with pytest.raises(ImmutableAuditError):
        event.delete()

    with (
        pytest.raises(DatabaseError),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute(
            "UPDATE audit_auditevent SET outcome = %s WHERE id = %s",
            ["FAILURE", event.pk],
        )
    with (
        pytest.raises(DatabaseError),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute("DELETE FROM audit_auditevent WHERE id = %s", [event.pk])


def test_model_constraints_user_area_and_file_rules(standard_user, area, manager):
    with pytest.raises(ValidationError):
        User.objects.create_user(
            email="bad@example.test",
            role=Role.STANDARD_USER,
            password="Correct-Horse-Battery-42!",
        )
    with pytest.raises(ValidationError):
        User.objects.create_user(
            email="bad2@example.test",
            role=Role.MANAGER,
            area=area,
            password="Correct-Horse-Battery-42!",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        FileRecord.objects.create(
            owner=standard_user,
            area_at_upload=area,
            original_filename="too-big.pdf",
            s3_object_key="objects/too-big",
            content_type="application/pdf",
            size_bytes=20 * 1024 * 1024 + 1,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        FileRecord.objects.create(
            owner=standard_user,
            area_at_upload=area,
            original_filename="bad.txt",
            s3_object_key="objects/bad-type",
            content_type="text/plain",
            size_bytes=10,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        FileRecord.objects.create(
            owner=manager,
            area_at_upload=None,
            original_filename="inconsistent.pdf",
            s3_object_key="objects/inconsistent",
            content_type="application/pdf",
            size_bytes=10,
            deleted_at=timezone.now(),
            deleted_by=None,
        )


def test_area_unique_name_case_insensitive(area):
    duplicate = Area(name="operations")
    with pytest.raises(IntegrityError), transaction.atomic():
        duplicate.save()


def test_manager_area_unique(manager, area):
    with pytest.raises(IntegrityError), transaction.atomic():
        ManagerArea.objects.create(manager=manager, area=area)


def test_health_endpoint_reports_aggregate_status(client, s3_bucket, settings):
    response = client.get(reverse("core:health"))
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "storage": "ok"},
    }
    assert response["X-Request-ID"]

    settings.S3_BUCKET_NAME = "missing-bucket"
    response = client.get(reverse("core:health"))
    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "checks": {"database": "ok", "storage": "error"},
    }
    body = response.content.decode().lower()
    assert "missing-bucket" not in body
    assert "exception" not in body
    assert response["Content-Type"].startswith("application/json")


def test_health_rejects_non_get(client):
    assert client.post(reverse("core:health")).status_code == 405


def test_request_id_and_security_headers(client):
    response = client.get(reverse("accounts:login"))
    request_id = response["X-Request-ID"]
    uuid.UUID(request_id)
    assert "default-src 'self'" in response["Content-Security-Policy"]
    assert "script-src 'self'" in response["Content-Security-Policy"]
    assert "unsafe-inline" not in response["Content-Security-Policy"]
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "same-origin"
    assert response["X-Frame-Options"] == "DENY"
    assert set(response["Vary"].split(", ")) == {"Cookie", "Accept-Language"}


@pytest.mark.django_db
def test_inactive_session_is_flushed_and_denied(standard_user):
    client = Client()
    client.force_login(standard_user)
    assert client.session.get(SESSION_KEY)
    standard_user.is_active = False
    standard_user.save(update_fields=["is_active"])
    response = client.get(reverse("documents:file_list"))
    assert response.status_code == 403
    assert "Access denied" in response.content.decode()
    assert SESSION_KEY not in client.session


def test_unauthenticated_normal_and_htmx_responses(client):
    target = reverse("documents:file_list")
    response = client.get(target)
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("accounts:login"))

    response = client.get(target, HTTP_HX_REQUEST="true")
    assert response.status_code == 401
    assert response["HX-Redirect"].startswith(reverse("accounts:login"))


def test_csrf_failure_is_generic_403_and_logout_requires_post():
    client = Client(enforce_csrf_checks=True)
    response = client.post(reverse("accounts:logout"))
    assert response.status_code == 403
    assert "Access denied" in response.content.decode()
    assert "CSRF" not in response.content.decode()
    assert client.get(reverse("accounts:logout")).status_code == 405


def test_logging_context_binds_request_id(client):
    assert get_request_id() is None
    response = client.get(reverse("core:home"))
    assert response.status_code == 302
    assert get_request_id() is None
