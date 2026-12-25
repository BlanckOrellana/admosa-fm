import uuid

from audit.models import AuditEvent
from core.logging import get_request_id
from core.network import get_client_ip, get_user_agent


class AuditService:
    def record(
        self,
        action_type,
        outcome,
        reason_code="",
        actor=None,
        attempted_email="",
        actor_area_id=None,
        actor_area_name="",
        target_file_id=None,
        file_name="",
        request=None,
    ):
        actor_email = (attempted_email or "").strip().lower()
        actor_user = None
        resolved_area_id = actor_area_id
        resolved_area_name = actor_area_name

        if actor is not None and getattr(actor, "pk", None):
            from accounts.models import User

            current_actor = (
                User.objects.select_related("area").filter(pk=actor.pk).first()
            )
            if current_actor is not None:
                actor_user = current_actor
                actor_email = current_actor.email
                if current_actor.area_id is not None:
                    resolved_area_id = current_actor.area_id
                    resolved_area_name = current_actor.area.name
                else:
                    resolved_area_id = None
                    resolved_area_name = ""

        source_ip = None
        user_agent = ""
        request_id = None
        if request is not None:
            source_ip = get_client_ip(request)
            user_agent = get_user_agent(request)
            raw_request_id = getattr(request, "request_id", None) or get_request_id()
            if raw_request_id:
                try:
                    request_id = uuid.UUID(str(raw_request_id))
                except (TypeError, ValueError):
                    request_id = uuid.uuid4()
            else:
                request_id = uuid.uuid4()
        else:
            request_id = uuid.uuid4()

        event = AuditEvent(
            action_type=action_type,
            outcome=outcome,
            reason_code=reason_code or "",
            actor_user=actor_user,
            actor_email_snapshot=actor_email[:254],
            actor_area_id_snapshot=resolved_area_id,
            actor_area_name_snapshot=(resolved_area_name or "")[:120],
            target_file_id=target_file_id,
            file_name_snapshot=(file_name or "")[:255],
            source_ip=source_ip,
            request_id=request_id,
            user_agent=user_agent,
        )
        event.save(force_insert=True)
        return event

    def login_success(self, request, user):
        return self.record(
            AuditEvent.ActionType.LOGIN_SUCCESS,
            AuditEvent.Outcome.SUCCESS,
            actor=user,
            request=request,
        )

    def login_failure(self, request, email, reason_code, actor=None):
        return self.record(
            AuditEvent.ActionType.LOGIN_FAILURE,
            AuditEvent.Outcome.FAILURE,
            reason_code=reason_code,
            actor=actor,
            attempted_email=email,
            request=request,
        )

    def logout(self, request, user):
        return self.record(
            AuditEvent.ActionType.LOGOUT,
            AuditEvent.Outcome.SUCCESS,
            actor=user,
            request=request,
        )

    def file_uploaded(self, request, user, file_record):
        return self.record(
            AuditEvent.ActionType.FILE_UPLOAD,
            AuditEvent.Outcome.SUCCESS,
            actor=user,
            target_file_id=file_record.id,
            file_name=file_record.original_filename,
            request=request,
        )

    def file_downloaded(self, request, user, file_record):
        return self.record(
            AuditEvent.ActionType.FILE_DOWNLOAD,
            AuditEvent.Outcome.SUCCESS,
            actor=user,
            target_file_id=file_record.id,
            file_name=file_record.original_filename,
            request=request,
        )

    def file_deleted(self, request, user, file_record):
        return self.record(
            AuditEvent.ActionType.FILE_DELETE,
            AuditEvent.Outcome.SUCCESS,
            actor=user,
            target_file_id=file_record.id,
            file_name=file_record.original_filename,
            request=request,
        )

    def denied_file_download(self, request, user, file_record, reason_code):
        return self.record(
            AuditEvent.ActionType.DENIED_FILE_DOWNLOAD,
            AuditEvent.Outcome.DENIED,
            reason_code=reason_code,
            actor=user,
            target_file_id=file_record.id,
            file_name=file_record.original_filename,
            request=request,
        )

    def denied_file_delete(self, request, user, file_record, reason_code):
        return self.record(
            AuditEvent.ActionType.DENIED_FILE_DELETE,
            AuditEvent.Outcome.DENIED,
            reason_code=reason_code,
            actor=user,
            target_file_id=file_record.id,
            file_name=file_record.original_filename,
            request=request,
        )
