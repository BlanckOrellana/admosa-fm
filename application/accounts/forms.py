from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import gettext, gettext_lazy

from accounts.constants import MAX_LOGIN_EMAIL_LENGTH
from accounts.models import Role, User
from accounts.services import UserAdministrationError, UserAdministrationService
from organization.models import Area, ManagerArea


class LoginForm(forms.Form):
    email = forms.EmailField(
        max_length=MAX_LOGIN_EMAIL_LENGTH,
        widget=forms.EmailInput(
            attrs={
                "autocomplete": "username",
                "autofocus": True,
                "class": "form-control",
                "placeholder": "name@example.org",
            }
        ),
    )
    password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "class": "form-control"}
        ),
    )


class BaseUserForm(forms.ModelForm):
    role = forms.ChoiceField(
        choices=Role.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    area = forms.ModelChoiceField(
        queryset=Area.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
        help_text=gettext_lazy("Required for standard users and area managers."),
    )
    managed_areas = forms.ModelMultipleChoiceField(
        queryset=Area.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(),
        help_text=gettext_lazy(
            "Required for managers. Only active areas can be newly assigned."
        ),
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    password1 = forms.CharField(
        label=gettext_lazy("Password"),
        required=False,
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password", "class": "form-control"}
        ),
    )
    password2 = forms.CharField(
        label=gettext_lazy("Confirm password"),
        required=False,
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password", "class": "form-control"}
        ),
    )

    def __init__(self, *args, request_user=None, **kwargs):
        self.request_user = request_user
        super().__init__(*args, **kwargs)
        instance = self.instance if self.instance and self.instance.pk else None
        if instance is not None:
            area_filter = Q(is_active=True)
            if instance.area_id:
                area_filter |= Q(pk=instance.area_id)
            self.fields["area"].queryset = Area.objects.filter(area_filter).order_by(
                "name"
            )
            managed_filter = Q(is_active=True) | Q(
                manager_assignments__manager=instance
            )
            self.fields["managed_areas"].queryset = (
                Area.objects.filter(managed_filter).distinct().order_by("name")
            )
            self.fields["managed_areas"].initial = list(
                ManagerArea.objects.filter(manager=instance).values_list(
                    "area_id", flat=True
                )
            )
        else:
            self.fields["area"].queryset = Area.objects.filter(is_active=True).order_by(
                "name"
            )
            self.fields["managed_areas"].queryset = Area.objects.filter(
                is_active=True
            ).order_by("name")
        self.fields["email"].widget.attrs.update(
            {
                "autocomplete": "off",
                "class": "form-control",
                "placeholder": "name@example.org",
            }
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        query = User.objects.filter(email__iexact=email)
        if self.instance.pk:
            query = query.exclude(pk=self.instance.pk)
        if query.exists():
            raise ValidationError(gettext("A user with this email already exists."))
        return email

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")
        if password1 or password2:
            if password1 != password2:
                raise ValidationError(gettext("The two password fields did not match."))
            candidate = User(
                email=self.cleaned_data.get("email", ""),
                role=self.cleaned_data.get("role", ""),
            )
            validate_password(password1, user=candidate)
        return password2

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get("role")
        area = cleaned_data.get("area")
        managed_areas = list(cleaned_data.get("managed_areas") or [])
        is_active = cleaned_data.get("is_active", False)
        instance = self.instance if self.instance.pk else None
        existing_area_id = instance.area_id if instance else None

        if role in (Role.STANDARD_USER, Role.AREA_MANAGER):
            if area is None:
                self.add_error(
                    "area", gettext("A home area is required for this role.")
                )
            elif not area.is_active and (
                instance is None or area.pk != existing_area_id or is_active
            ):
                self.add_error("area", gettext("Inactive areas cannot be assigned."))
            if managed_areas:
                self.add_error(
                    "managed_areas",
                    gettext("Managed areas are not allowed for this role."),
                )
        elif role == Role.MANAGER:
            if area is not None:
                self.add_error("area", gettext("Managers must not have a home area."))
            if not managed_areas:
                self.add_error(
                    "managed_areas",
                    gettext("A manager must have at least one managed area."),
                )
            else:
                existing_ids = set()
                if instance is not None:
                    existing_ids = set(
                        ManagerArea.objects.filter(manager=instance).values_list(
                            "area_id", flat=True
                        )
                    )
                for managed_area in managed_areas:
                    if (
                        not managed_area.is_active
                        and managed_area.pk not in existing_ids
                    ):
                        self.add_error(
                            "managed_areas",
                            gettext("Inactive areas cannot be newly assigned."),
                        )
                        break
        elif role == Role.ADMINISTRATOR:
            if area is not None:
                self.add_error(
                    "area", gettext("Administrators must not have a home area.")
                )
            if managed_areas:
                self.add_error(
                    "managed_areas",
                    gettext("Administrators must not have managed areas."),
                )

        if (
            instance is not None
            and role
            and isinstance(cleaned_data.get("is_active"), bool)
        ):
            try:
                UserAdministrationService().validate_guards(
                    self.request_user, instance, role, is_active
                )
            except UserAdministrationError as exc:
                self.add_error(None, str(exc))
        return cleaned_data

    class Meta:
        model = User
        fields = ["email", "role", "area", "is_active"]


class UserCreateForm(BaseUserForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].required = True
        self.fields["password2"].required = True

    def clean_password2(self):
        password2 = super().clean_password2()
        if not self.cleaned_data.get("password1"):
            raise ValidationError(gettext("A password is required."))
        return password2


class UserEditForm(BaseUserForm):
    pass
