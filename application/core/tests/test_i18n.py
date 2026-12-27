import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.constants import GENERIC_LOGIN_ERROR

pytestmark = pytest.mark.django_db


def set_language(client, language, next_url="/"):
    return client.post(
        reverse("set_language"),
        {"language": language, "next": next_url},
    )


def test_language_switch_renders_spanish_and_restores_english(client):
    response = client.get(reverse("accounts:login"))
    content = response.content.decode()
    assert '<html lang="en">' in content
    assert "Sign in" in content
    assert "Español" in content

    response = set_language(client, "es", reverse("accounts:login"))
    assert response.status_code == 302
    assert response["Location"] == reverse("accounts:login")
    assert client.cookies["django_language"].value == "es"

    response = client.get(reverse("accounts:login"))
    content = response.content.decode()
    assert '<html lang="es">' in content
    assert "Iniciar sesión" in content
    assert "Correo electrónico" in content
    assert "Contraseña" in content
    assert "English" in content
    assert "Sign in" not in content

    response = set_language(client, "en", reverse("accounts:login"))
    assert response.status_code == 302
    response = client.get(reverse("accounts:login"))
    content = response.content.decode()
    assert '<html lang="en">' in content
    assert "Sign in" in content
    assert "Español" in content


def test_spanish_authenticated_navigation_and_role_labels(client, admin_user):
    client.force_login(admin_user)
    set_language(client, "es")

    response = client.get(reverse("documents:file_list"))
    content = response.content.decode()
    assert "Archivos" in content
    assert "Cargar archivo" in content
    assert "Cerrar sesión" in content
    assert "Administrador" in content
    assert "English" in content

    response = client.get(reverse("accounts:user_list"))
    content = response.content.decode()
    assert "Usuarios" in content
    assert "Crear usuario" in content
    assert "Correo electrónico" in content
    assert "Rol" in content

    response = client.get(reverse("audit:audit_list"))
    content = response.content.decode()
    assert "Historial de auditoría" in content
    assert "Todas las acciones" in content
    assert "Inicio de sesión exitoso" in content
    assert "Inicio de sesión fallido" in content


def test_spanish_login_error_and_upload_validation_messages(client, standard_user):
    set_language(client, "es")

    response = client.post(
        reverse("accounts:login"),
        {"email": standard_user.email, "password": "wrong-password"},
    )
    content = response.content.decode()
    assert "Correo electrónico o contraseña incorrectos." in content
    assert GENERIC_LOGIN_ERROR not in content

    client.force_login(standard_user)
    response = client.post(
        reverse("documents:file_upload"),
        {
            "file": SimpleUploadedFile(
                "script.html",
                b"<script>alert(1)</script>",
                content_type="text/html",
            )
        },
    )
    content = response.content.decode()
    assert response.status_code == 200
    assert "No se pudo cargar el archivo." in content
    assert "Solo se permiten archivos PDF, PNG y JPEG." in content
