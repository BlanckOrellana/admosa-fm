from dataclasses import dataclass

from axes.handlers.proxy import AxesProxyHandler
from django.contrib.auth import authenticate, login

from accounts.models import User
from audit.services import AuditService


@dataclass
class LoginResult:
    user: object = None
    throttled: bool = False
    reason: str = ""

    @property
    def succeeded(self):
        return self.user is not None


class LoginService:
    def normalize_email(self, email):
        return (email or "").strip().lower()

    def authenticate(self, request, email, password):
        email = self.normalize_email(email)
        credentials = {"email": email, "password": password}
        audit = AuditService()

        if not AxesProxyHandler.is_allowed(request, credentials):
            request.axes_locked_out = True
            audit.login_failure(
                request,
                email,
                "THROTTLED",
                actor=User.objects.filter(email__iexact=email).first(),
            )
            return LoginResult(throttled=True, reason="THROTTLED")

        user = authenticate(request, email=email, password=password)
        if user is not None and user.is_active:
            login(request, user)
            audit.login_success(request, user)
            return LoginResult(user=user)

        candidate = User.objects.filter(email__iexact=email).first()
        if (
            candidate is not None
            and not candidate.is_active
            and candidate.check_password(password)
        ):
            reason = "INACTIVE_ACCOUNT"
        else:
            reason = "INVALID_CREDENTIALS"
        audit.login_failure(
            request,
            email,
            reason,
            actor=candidate,
        )
        if getattr(request, "axes_locked_out", False):
            request.axes_locked_out = False
        return LoginResult(reason=reason)
