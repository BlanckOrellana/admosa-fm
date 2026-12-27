from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext, gettext_lazy

from accounts.constants import MAX_LOGIN_EMAIL_LENGTH
from accounts.managers import UserManager


class Role(models.TextChoices):
    STANDARD_USER = "STANDARD_USER", gettext_lazy("Standard user")
    AREA_MANAGER = "AREA_MANAGER", gettext_lazy("Area manager")
    MANAGER = "MANAGER", gettext_lazy("Manager")
    ADMINISTRATOR = "ADMINISTRATOR", gettext_lazy("Administrator")


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(
        max_length=MAX_LOGIN_EMAIL_LENGTH,
        unique=True,
        validators=[EmailValidator()],
    )
    role = models.CharField(max_length=32, choices=Role.choices)
    area = models.ForeignKey(
        "organization.Area",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="users",
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ["email"]
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_user_email_ci_unique",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        role__in=[Role.STANDARD_USER, Role.AREA_MANAGER],
                        area__isnull=False,
                    )
                    | Q(role__in=[Role.MANAGER, Role.ADMINISTRATOR], area__isnull=True)
                ),
                name="accounts_user_role_area_consistent",
            ),
            models.CheckConstraint(
                condition=Q(is_staff=False, is_superuser=False),
                name="accounts_user_no_django_admin_privileges",
            ),
        ]

    def __str__(self):
        return self.email

    def clean(self):
        super().clean()
        self.email = self.email.strip().lower()
        if (
            self.role in (Role.STANDARD_USER, Role.AREA_MANAGER)
            and self.area_id is None
        ):
            raise ValidationError({"area": gettext("This role requires a home area.")})
        if self.role in (Role.MANAGER, Role.ADMINISTRATOR) and self.area_id is not None:
            raise ValidationError(
                {"area": gettext("This role must not have a home area.")}
            )
        if self.is_active and self.area_id is not None and not self.area.is_active:
            raise ValidationError(
                {"area": gettext("An active user requires an active home area.")}
            )

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def is_standard_user(self):
        return self.role == Role.STANDARD_USER

    @property
    def is_area_manager(self):
        return self.role == Role.AREA_MANAGER

    @property
    def is_manager(self):
        return self.role == Role.MANAGER

    @property
    def is_administrator(self):
        return self.role == Role.ADMINISTRATOR
