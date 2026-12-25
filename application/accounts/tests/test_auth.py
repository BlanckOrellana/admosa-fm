import pytest
from django.contrib.auth import SESSION_KEY
from django.urls import reverse

from accounts.constants import GENERIC_LOGIN_ERROR
from accounts.models import Role
from audit.models import AuditEvent

pytestmark = pytest.mark.django_db


def login(client, email, password, **extra):
    data = {"email": email, "password": password}
    data.update(extra)
    return client.post(reverse("accounts:login"), data)


def test_successful_login_normalizes_email_sets_session_and_audits(
    client, standard_user
):
    response = login(client, "  STANDARD@EXAMPLE.TEST ", "Correct-Horse-Battery-42!")
    assert response.status_code == 303
    assert response["Location"] == reverse("documents:file_list")
    assert client.session.get(SESSION_KEY) == str(standard_user.pk)
    standard_user.refresh_from_db()
    assert standard_user.last_login is not None

    event = AuditEvent.objects.get(action_type=AuditEvent.ActionType.LOGIN_SUCCESS)
    assert event.actor_user_id == standard_user.pk
    assert event.actor_email_snapshot == standard_user.email
    assert event.actor_area_id_snapshot == standard_user.area_id
    assert event.actor_area_name_snapshot == standard_user.area.name
    assert event.source_ip == "127.0.0.1"
    assert str(event.request_id) == response["X-Request-ID"]
    assert event.outcome == AuditEvent.Outcome.SUCCESS
    assert "password" not in event.reason_code.lower()


def test_successful_login_respects_safe_next_only(client, standard_user):
    response = login(
        client,
        standard_user.email,
        "Correct-Horse-Battery-42!",
        next="/files/?q=report",
    )
    assert response.status_code == 303
    assert response["Location"] == "/files/?q=report"

    client.post(reverse("accounts:logout"))
    response = login(
        client,
        standard_user.email,
        "Correct-Horse-Battery-42!",
        next="https://evil.example/steal",
    )
    assert response.status_code == 303
    assert response["Location"] == reverse("documents:file_list")


def test_invalid_credentials_use_generic_error_and_audit_attempt(client, standard_user):
    response = login(client, standard_user.email.upper(), "wrong-password")
    assert response.status_code == 200
    assert GENERIC_LOGIN_ERROR in response.content.decode()
    event = AuditEvent.objects.get(action_type=AuditEvent.ActionType.LOGIN_FAILURE)
    assert event.outcome == AuditEvent.Outcome.FAILURE
    assert event.reason_code == "INVALID_CREDENTIALS"
    assert event.actor_user_id == standard_user.pk
    assert event.actor_email_snapshot == standard_user.email
    assert event.source_ip == "127.0.0.1"

    response = login(client, "unknown.person@example.test", "irrelevant-password")
    assert response.status_code == 200
    assert response.content.decode().count(GENERIC_LOGIN_ERROR) == 1
    second = AuditEvent.objects.exclude(pk=event.pk).get()
    assert second.actor_user is None
    assert second.actor_email_snapshot == "unknown.person@example.test"
    assert second.reason_code == "INVALID_CREDENTIALS"


def test_inactive_account_failure_reason_and_no_login(make_user, area, client):
    user = make_user("inactive@example.test", Role.STANDARD_USER, area, is_active=False)
    response = login(client, user.email, "Correct-Horse-Battery-42!")
    assert response.status_code == 200
    assert GENERIC_LOGIN_ERROR in response.content.decode()
    assert SESSION_KEY not in client.session
    event = AuditEvent.objects.get(action_type=AuditEvent.ActionType.LOGIN_FAILURE)
    assert event.reason_code == "INACTIVE_ACCOUNT"
    assert event.actor_user_id == user.pk


def test_axes_throttles_after_five_failures_and_records_audit(client, standard_user):
    for attempt in range(5):
        response = login(client, standard_user.email, "wrong-password")
        assert response.status_code == 200, attempt
        assert GENERIC_LOGIN_ERROR in response.content.decode()

    response = login(client, standard_user.email, "wrong-password")
    assert response.status_code == 429
    assert response["Retry-After"] == "900"
    assert GENERIC_LOGIN_ERROR in response.content.decode()
    throttled = AuditEvent.objects.filter(
        action_type=AuditEvent.ActionType.LOGIN_FAILURE, reason_code="THROTTLED"
    )
    assert throttled.count() == 1
    assert throttled.get().actor_user_id == standard_user.pk

    response = login(client, standard_user.email, "Correct-Horse-Battery-42!")
    assert response.status_code == 429
    assert SESSION_KEY not in client.session


def test_axios_throttle_is_scoped_by_normalized_email_and_ip(
    client, standard_user, area_manager
):
    for _ in range(5):
        login(client, standard_user.email, "wrong-password")
    response = login(client, standard_user.email, "wrong-password")
    assert response.status_code == 429

    response = login(client, area_manager.email, "Correct-Horse-Battery-42!")
    assert response.status_code == 303


def test_successful_login_resets_failure_count(client, standard_user):
    for _ in range(4):
        response = login(client, standard_user.email, "wrong-password")
        assert response.status_code == 200
    response = login(client, standard_user.email, "Correct-Horse-Battery-42!")
    assert response.status_code == 303
    client.post(reverse("accounts:logout"))

    for _ in range(4):
        response = login(client, standard_user.email, "wrong-password")
        assert response.status_code == 200
    response = login(client, standard_user.email, "Correct-Horse-Battery-42!")
    assert response.status_code == 303


def test_logout_requires_post_audits_and_flushes_session(client, standard_user):
    login(client, standard_user.email, "Correct-Horse-Battery-42!")
    response = client.post(reverse("accounts:logout"))
    assert response.status_code == 303
    assert response["Location"] == reverse("accounts:login")
    assert SESSION_KEY not in client.session
    assert AuditEvent.objects.filter(
        action_type=AuditEvent.ActionType.LOGOUT,
        outcome=AuditEvent.Outcome.SUCCESS,
        actor_user=standard_user,
    ).exists()
    assert client.get(reverse("documents:file_list")).status_code == 302


def test_login_page_redirects_authenticated_active_user(client, standard_user):
    client.force_login(standard_user)
    response = client.get(reverse("accounts:login"))
    assert response.status_code == 302
    assert response["Location"] == reverse("documents:file_list")


def test_login_template_has_generic_form_and_no_recovery_links(client):
    response = client.get(reverse("accounts:login"))
    content = response.content.decode()
    assert response.status_code == 200
    assert "Sign in" in content
    assert 'name="email"' in content
    assert 'name="password"' in content
    assert "csrfmiddlewaretoken" in content
    assert "Forgot password" not in content
    assert "Register" not in content
