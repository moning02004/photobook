import os

from django.core.exceptions import ImproperlyConfigured

from .base import *
from .database import parse_database_url


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"운영 설정에는 {name} 환경변수가 필요합니다.")
    return value


DEBUG = False
SECRET_KEY = require_env("DJANGO_SECRET_KEY")

# 공개 호스트 + 웹 컨테이너가 부르는 이름(api, photobook-api) + probe 의 localhost
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS") or ["localhost"]

DATABASES = {"default": parse_database_url(require_env("DATABASE_URL"))}

STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "s3").strip().lower()
if STORAGE_BACKEND == "s3":
    S3_BUCKET = require_env("S3_BUCKET")

FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEYS") or [require_env("FIELD_ENCRYPTION_KEYS")]

REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]}

REFRESH_COOKIE_SECURE = env_flag("REFRESH_COOKIE_SECURE", True)
SESSION_COOKIE_SECURE = REFRESH_COOKIE_SECURE
CSRF_COOKIE_SECURE = REFRESH_COOKIE_SECURE
