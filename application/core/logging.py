import json
import logging
import time
from contextvars import ContextVar
from datetime import UTC, datetime

_request_id_var = ContextVar("request_id", default=None)


def set_request_id(request_id):
    return _request_id_var.set(request_id)


def reset_request_id(token):
    _request_id_var.reset(token)


def get_request_id():
    return _request_id_var.get()


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = get_request_id()
        if request_id:
            payload["request_id"] = request_id
        for field in (
            "route",
            "method",
            "status",
            "duration_ms",
            "exception_class",
            "operation",
            "checks",
            "orphan_object_created",
        ):
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info and record.exc_info[0]:
            payload["exception_class"] = record.exc_info[0].__name__
        return json.dumps(payload, default=str)


def log_duration(start_monotonic):
    return int((time.monotonic() - start_monotonic) * 1000)
