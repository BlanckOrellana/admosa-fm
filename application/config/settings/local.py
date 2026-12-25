import os

os.environ.setdefault(
    "DJANGO_SECRET_KEY", "local-development-only-change-before-deployment"
)
os.environ.setdefault("DJANGO_DEBUG", "true")

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"]
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME", "admosa-local-files")
