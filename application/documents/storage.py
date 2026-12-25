import logging
from datetime import UTC, datetime

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


class StorageObjectNotFound(StorageError):
    pass


def build_object_key(file_uuid, moment=None):
    moment = moment or datetime.now(UTC)
    return f"objects/{moment:%Y}/{moment:%m}/{file_uuid}"


class StorageService:
    def __init__(self, bucket_name=None, client=None):
        self._bucket_name = bucket_name or settings.S3_BUCKET_NAME
        self._client = client

    @property
    def bucket_name(self):
        return self._bucket_name

    @property
    def client(self):
        if self._client is None:
            endpoint_url = settings.S3_ENDPOINT_URL
            config = Config(
                signature_version="s3v4",
                s3={"addressing_style": "path" if endpoint_url else "auto"},
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=30,
            )
            client_kwargs = {
                "region_name": settings.AWS_REGION,
                "config": config,
            }
            if endpoint_url:
                client_kwargs["endpoint_url"] = endpoint_url
            self._client = boto3.client("s3", **client_kwargs)
        return self._client

    def _require_bucket(self):
        if not self._bucket_name:
            raise StorageError("Storage is not configured.")
        return self._bucket_name

    def head_bucket(self):
        bucket = self._require_bucket()
        try:
            self.client.head_bucket(Bucket=bucket)
        except (BotoCoreError, ClientError) as exc:
            logger.error(
                "storage_head_bucket_failed",
                extra={"exception_class": type(exc).__name__},
            )
            raise StorageError("Storage check failed.") from None

    def put_object(self, fileobj, object_key, content_type, content_length):
        bucket = self._require_bucket()
        try:
            self.client.put_object(
                Bucket=bucket,
                Key=object_key,
                Body=fileobj,
                ContentType=content_type,
                ContentLength=content_length,
                ServerSideEncryption="AES256",
            )
        except (BotoCoreError, ClientError) as exc:
            logger.error(
                "storage_put_failed",
                extra={"exception_class": type(exc).__name__},
            )
            raise StorageError("Could not store the submitted file.") from None

    def head_object(self, object_key):
        bucket = self._require_bucket()
        try:
            response = self.client.head_object(Bucket=bucket, Key=object_key)
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                raise StorageObjectNotFound("Stored object not found.") from None
            logger.error(
                "storage_head_object_failed",
                extra={"exception_class": type(exc).__name__},
            )
            raise StorageError("Could not inspect stored object.") from None
        except BotoCoreError as exc:
            logger.error(
                "storage_head_object_failed",
                extra={"exception_class": type(exc).__name__},
            )
            raise StorageError("Could not inspect stored object.") from None

        content_length = response.get("ContentLength")
        return {
            "content_length": int(content_length)
            if content_length is not None
            else None,
            "content_type": response.get("ContentType", ""),
            "delete_marker": response.get("DeleteMarker", False),
        }

    def get_object(self, object_key):
        bucket = self._require_bucket()
        try:
            response = self.client.get_object(Bucket=bucket, Key=object_key)
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                raise StorageObjectNotFound("Stored object not found.") from None
            logger.error(
                "storage_get_failed",
                extra={"exception_class": type(exc).__name__},
            )
            raise StorageError("Could not retrieve the stored file.") from None
        except BotoCoreError as exc:
            logger.error(
                "storage_get_failed",
                extra={"exception_class": type(exc).__name__},
            )
            raise StorageError("Could not retrieve the stored file.") from None
        return response
