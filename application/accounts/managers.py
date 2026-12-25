from django.contrib.auth.base_user import BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def normalize_email(self, email):
        email = (email or "").strip().lower()
        if not email:
            raise ValueError("The email address is required.")
        return email

    def get_by_natural_key(self, email):
        return self.get(email__iexact=self.normalize_email(email))

    def create_user(self, email, password=None, **extra_fields):
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", "ADMINISTRATOR")
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        if extra_fields.get("role") != "ADMINISTRATOR":
            raise ValueError("A superuser must have the ADMINISTRATOR role.")
        return self.create_user(email=email, password=password, **extra_fields)

    def active(self):
        return self.get_queryset().filter(is_active=True)

    def by_role(self, role):
        return self.get_queryset().filter(role=role)


class UserQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def administrators(self):
        return self.filter(role="ADMINISTRATOR")

    def case_insensitive_email(self, email):
        return self.filter(email__iexact=(email or "").strip().lower())
