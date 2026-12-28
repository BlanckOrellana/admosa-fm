import boto3
import pytest
from moto import mock_aws

from accounts.models import Role, User
from organization.models import Area, ManagerArea

PASSWORD = "Correct-Horse-Battery-42!"


@pytest.fixture
def area(db):
    return Area.objects.create(name="Operations")


@pytest.fixture
def finance_area(db):
    return Area.objects.create(name="Finance")


@pytest.fixture
def research_area(db):
    return Area.objects.create(name="Research")


@pytest.fixture
def make_user(db):
    def _make_user(email, role, area=None, is_active=True, password=PASSWORD):
        user = User.objects.create_user(
            email=email,
            role=role,
            area=area,
            is_active=is_active,
            password=password,
        )
        return user

    return _make_user


@pytest.fixture
def standard_user(make_user, area):
    return make_user("standard@example.test", Role.STANDARD_USER, area)


@pytest.fixture
def area_manager(make_user, area):
    return make_user("area.manager@example.test", Role.AREA_MANAGER, area)


@pytest.fixture
def manager(make_user, area, finance_area):
    user = make_user("manager@example.test", Role.MANAGER)
    ManagerArea.objects.create(manager=user, area=area)
    ManagerArea.objects.create(manager=user, area=finance_area)
    return user


@pytest.fixture
def admin_user(make_user):
    return make_user("admin@example.test", Role.ADMINISTRATOR)


@pytest.fixture
def s3_bucket(settings):
    settings.S3_BUCKET_NAME = "admosa-test-bucket"
    settings.AWS_REGION = "us-east-2"
    settings.S3_ENDPOINT_URL = None
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        client.create_bucket(
            Bucket=settings.S3_BUCKET_NAME,
            CreateBucketConfiguration={"LocationConstraint": "us-east-2"},
        )
        yield client


@pytest.fixture
def uploaded_pdf(client, standard_user, s3_bucket):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse

    client.force_login(standard_user)
    response = client.post(
        reverse("documents:file_upload"),
        {
            "file": SimpleUploadedFile(
                "report.pdf",
                b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n",
                content_type="application/pdf",
            )
        },
    )
    assert response.status_code == 303
    from documents.models import FileRecord

    return FileRecord.objects.get(owner=standard_user)
