FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=photobook_api.settings.product

# 내정보의 버전 표기. 릴리스 워크플로가 태그(v2026.12.27-3)와 날짜를 넘긴다
ARG APP_VERSION=dev
ARG APP_RELEASED_AT=""
ENV APP_VERSION=${APP_VERSION} APP_RELEASED_AT=${APP_RELEASED_AT}

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt

COPY . .
# 관리자 화면 정적 파일 (빌드 때 한 번, 값은 아무거나)
RUN DJANGO_SECRET_KEY=build DATABASE_URL=postgres://u:p@localhost/db STORAGE_BACKEND=local FIELD_ENCRYPTION_KEYS=build \
    python manage.py collectstatic --noinput -v 0

RUN useradd --uid 10001 --no-create-home app && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD \
    python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/healthz')" || exit 1

# RUN_MIGRATIONS=1(기본)이면 뜨기 전에 DB 마이그레이션. 쿠버네티스는 initContainer 가 하므로 0
ENTRYPOINT ["sh", "-c", "if [ \"${RUN_MIGRATIONS:-1}\" = 1 ]; then python manage.py migrate --noinput || exit 1; fi; exec \"$@\"", "--"]
CMD ["gunicorn", "photobook_api.asgi:application", "-k", "uvicorn.workers.UvicornWorker", \
     "-w", "2", "-b", "0.0.0.0:8000", "--timeout", "120", "--forwarded-allow-ips", "*"]
