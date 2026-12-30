"""DB 접속: 바깥에 이미 있는 PostgreSQL 을 DATABASE_URL 하나로 쓴다.

  DATABASE_URL=postgres://user:password@db.example.com:5432/photobook?sslmode=require
  비밀번호의 @ : / 는 %40 %3A %2F 로 적는다. 쿼리(sslmode, connect_timeout …)는 psycopg 옵션으로 넘긴다.
"""
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

POSTGRES_SCHEMES = {"postgres", "postgresql", "pgsql"}
# 워커마다 미리 열어 둔 접속을 돌려 쓴다 (ASGI 에서는 CONN_MAX_AGE 대신 풀)
POOL = {"min_size": 1, "max_size": 4}


FORMAT = "postgres://사용자:비밀번호@호스트:5432/DB이름"


def parse_database_url(url: str) -> dict:
    """빠진 것이 있으면 무엇이 빠졌는지 말해 준다 (postgres://photobook 처럼 쓰면 photobook 이 호스트로 읽혀 엉뚱한 접속 오류가 난다)"""
    parts = urlsplit(url.strip())
    if parts.scheme not in POSTGRES_SCHEMES:
        raise ImproperlyConfigured(f"DATABASE_URL 은 {FORMAT} 형식이어야 합니다.")
    missing = [label for label, ok in (("사용자", parts.username), ("호스트", parts.hostname),
                                       ("DB이름", parts.path.lstrip("/"))) if not ok]
    if missing:
        raise ImproperlyConfigured(
            f"DATABASE_URL 에 {'·'.join(missing)}이(가) 없습니다. {FORMAT} 형식으로 모두 적어 주세요 "
            f"(비밀번호의 @ : / 는 %40 %3A %2F).")
    try:
        port = parts.port
    except ValueError:
        raise ImproperlyConfigured("DATABASE_URL 의 포트가 숫자가 아닙니다.") from None
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parts.path.lstrip("/")),
        "USER": unquote(parts.username),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname,
        "PORT": str(port) if port else "",
        "OPTIONS": {**dict(parse_qsl(parts.query)), "pool": POOL},
    }
