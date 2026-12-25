import logging

from django.db import DatabaseError, connection

logger = logging.getLogger(__name__)

CHECK_OK = "ok"
CHECK_ERROR = "error"


class HealthService:
    def check(self):
        checks = {
            "database": self._check_database(),
            "storage": self._check_storage(),
        }
        return all(value == CHECK_OK for value in checks.values()), checks

    def _check_database(self):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            return CHECK_OK
        except DatabaseError as exc:
            logger.error(
                "health_database_check_failed",
                extra={"exception_class": type(exc).__name__},
            )
            return CHECK_ERROR

    def _check_storage(self):
        from documents.storage import StorageError, StorageService

        try:
            StorageService().head_bucket()
            return CHECK_OK
        except StorageError as exc:
            logger.error(
                "health_storage_check_failed",
                extra={"exception_class": type(exc).__name__},
            )
            return CHECK_ERROR
