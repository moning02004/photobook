"""개발용: DATABASE_URL 이 있으면 그 PostgreSQL, 없으면 SQLite. STORAGE_BACKEND=s3 로 바깥 버킷도 시험할 수 있다."""
import os

from .base import *
from .database import parse_database_url

DEBUG = True
ALLOWED_HOSTS = ["*"]

if os.environ.get("DATABASE_URL", "").strip():
    DATABASES = {"default": parse_database_url(os.environ["DATABASE_URL"])}
