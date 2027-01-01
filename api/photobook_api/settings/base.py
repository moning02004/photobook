"""포토북 API 공통 설정 (개발·테스트 기본값). 운영은 settings/product.py.

웹과 API 는 같은 주소(origin)를 쓴다: 모든 API 는 /api/ 아래에 있고, 웹(Next.js)이 /api 를 API 로 넘기거나
(docker compose) Ingress 가 /api 를 API 로 보낸다(쿠버네티스). 그래서 CORS 가 필요 없고 로그인 쿠키도 같은 사이트 쿠키다.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env_flag(name: str, default: bool = False) -> bool:
    v = os.environ.get(name, "").strip().lower()
    return default if not v else v in ("1", "true", "yes", "on")


def env_list(name: str) -> list[str]:
    return [v.strip() for v in os.environ.get(name, "").split(",") if v.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "django-insecure-dev-only-do-not-deploy")
DEBUG = env_flag("DJANGO_DEBUG", True)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "apps.accounts",
    "apps.sso",
    "apps.groups",
    "apps.synology",
    "apps.photos",
    "apps.kidsnote",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "photobook_api.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

ASGI_APPLICATION = "photobook_api.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"  # "이번 달" 경계를 한국 시간으로
USE_I18N = True
USE_TZ = True

# 관리자 화면(/api/admin) 정적 파일. 웹과 주소를 나누므로 /api 아래에 둔다
STATIC_URL = "/api/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
APPEND_SLASH = False

# 사진 올리기 한도 (휴대폰 원본도 받는다)
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 200

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "apps.files.errors.exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "180/min",
        "login": "10/min",
        "photo": "60/min",
        # AI 사진 고르기는 로컬 모델이라도 오래 걸리니 따로 센다
        "curate": "30/hour",
        "export": "30/hour",
    },
    "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%S%z",
}

if len(sys.argv) > 1 and sys.argv[1] == "test":
    REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = []
    REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {k: "100000/min" for k in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=20),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=30),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# 로그인 유지 쿠키. 웹과 API 가 같은 주소라 Lax 로 충분하다. https 로 열면 Secure.
REFRESH_COOKIE_NAME = "photobook_refresh"
REFRESH_COOKIE_PATH = "/api/auth/"
REFRESH_COOKIE_SAMESITE = "Lax"
REFRESH_COOKIE_SECURE = env_flag("REFRESH_COOKIE_SECURE", False)

# 처음 한 명(관리자)은 화면에서 가입할 수 있다. 그 뒤로는 관리자가 만들거나 통합 로그인으로 들어온다.
ALLOW_SIGNUP = env_flag("ALLOW_SIGNUP", False)

# 프록시(웹의 /api 넘김, Ingress) 뒤에서 원래 주소를 믿는다. ALLOWED_HOSTS 가 호스트를 다시 거른다.
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# 공개 웹 주소 (통합 로그인이 돌아갈 곳). 비우면 요청 주소로
PUBLIC_WEB_ORIGIN = os.environ.get("PUBLIC_WEB_ORIGIN", "").rstrip("/")

# ---- 파일 (사진) ------------------------------------------------------------
# s3    : 바깥 S3 호환 버킷 (운영). S3_* 환경변수 — apps/files/storage.py
# local : 이 서버 폴더 (개발·테스트용)
STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "local").strip().lower()
LOCAL_STORAGE_ROOT = Path(os.environ.get("LOCAL_STORAGE_ROOT") or BASE_DIR / "media")
S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "").strip() or None
S3_PUBLIC_ENDPOINT_URL = os.environ.get("S3_PUBLIC_ENDPOINT_URL", "").strip() or None
S3_REGION = os.environ.get("S3_REGION", "").strip() or "us-east-1"
S3_BUCKET = os.environ.get("S3_BUCKET", "").strip()
S3_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY_ID", "").strip()
S3_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_ACCESS_KEY", "").strip()
S3_PREFIX = os.environ.get("S3_PREFIX", "photobook").strip().strip("/")
# 1(기본): 사진을 이 서버(/api/files/…)를 거쳐 준다 → 버킷을 바깥에 열지 않아도 된다
# 0: 버킷의 서명 주소(presigned)를 그대로 준다 (S3_PUBLIC_ENDPOINT_URL 이 휴대폰에서 닿아야 함)
STORAGE_PROXY = env_flag("STORAGE_PROXY", True)

# ---- AI 사진 고르기 ---------------------------------------------------------
# openai_compat : Ollama 같은 OpenAI 호환 서버의 비전 모델 (기본 gemma4, 집의 로컬 모델)
# none          : 끔 (사진은 손으로 고른다)
AI_PROVIDER = os.environ.get("AI_PROVIDER", "none").strip().lower()
AI_TIMEOUT_SECONDS = float(os.environ.get("AI_TIMEOUT_SECONDS", "300"))
OPENAI_COMPAT_BASE_URL = os.environ.get("OPENAI_COMPAT_BASE_URL", "").strip().rstrip("/")
OPENAI_COMPAT_API_KEY = os.environ.get("OPENAI_COMPAT_API_KEY", "").strip()
OPENAI_COMPAT_MODEL = os.environ.get("OPENAI_COMPAT_MODEL", "").strip() or "gemma4"
# 한 번에 모델에 보내는 사진 수 (비전 모델 문맥이 작으면 줄인다)
AI_BATCH_SIZE = max(1, int(os.environ.get("AI_BATCH_SIZE", "6")))
# 한 번 고르기에서 AI 가 보는 사진 최대 수 (나머지는 흐림·중복을 걸러 줄인다)
AI_MAX_CANDIDATES = int(os.environ.get("AI_MAX_CANDIDATES", "240"))
# AI 에게 보여 줄 후보 = 고를 장 수 × 이 값 (최소 36, 최대 AI_MAX_CANDIDATES). 크면 더 꼼꼼하지만 오래 걸린다
AI_POOL_FACTOR = max(1, int(os.environ.get("AI_POOL_FACTOR", "3")))
# 동시에 보내는 묶음 수 (Ollama: OLLAMA_NUM_PARALLEL 이 이 값 이상이어야 실제로 함께 처리한다)
AI_CONCURRENCY = max(1, int(os.environ.get("AI_CONCURRENCY", "2")))
# 사진 한 묶음을 기다리는 최대 시간: 넘으면 그 묶음만 건너뛴다 (한 묶음이 포토북 전체를 붙잡지 않게)
AI_BATCH_TIMEOUT_SECONDS = float(os.environ.get("AI_BATCH_TIMEOUT_SECONDS", "90"))

# ---- 투게더 ------------------------------------------------------------------
# 투게더 푸시 빌리기 (apps/sso/together.py): 새 사진·포토북 완성 알림. 비우면 알림 없음
TOGETHER_NOTIFY_URL = os.environ.get("TOGETHER_NOTIFY_URL", "").strip()
TOGETHER_NOTIFY_KEY = os.environ.get("TOGETHER_NOTIFY_KEY", "").strip()

# ---- 시놀로지 ----------------------------------------------------------------
# NAS 가 자체 서명 인증서면 0 (집 안 주소로만 붙을 때)
SYNOLOGY_VERIFY_SSL = env_flag("SYNOLOGY_VERIFY_SSL", True)
SYNOLOGY_TIMEOUT_SECONDS = float(os.environ.get("SYNOLOGY_TIMEOUT_SECONDS", "30"))
# 새 사진 확인 주기(분). 0 이면 화면을 열 때만 확인
SYNC_INTERVAL_MINUTES = int(os.environ.get("SYNC_INTERVAL_MINUTES", "60"))
# 키즈노트: 비공식 주소라 천천히 — 새 글 확인 간격(분)·요청 사이 간격(초)·한 쪽 크기
KIDSNOTE_INTERVAL_MINUTES = int(os.environ.get("KIDSNOTE_INTERVAL_MINUTES", "360"))
KIDSNOTE_PAUSE_SECONDS = float(os.environ.get("KIDSNOTE_PAUSE_SECONDS", "5"))
# 글 하나의 사진을 받고 다음 글 사진까지 쉬는 초 (한 글의 사진은 한 번에)
KIDSNOTE_ENTRY_PAUSE_SECONDS = float(os.environ.get("KIDSNOTE_ENTRY_PAUSE_SECONDS", "60"))
# API 서버 안의 키즈노트 전용 일꾼 (여러 개 띄워도 한 아이는 하나만 맡는다). 끄려면 0
KIDSNOTE_WORKER = os.environ.get("KIDSNOTE_WORKER", "1") == "1"
KIDSNOTE_TIMEOUT_SECONDS = float(os.environ.get("KIDSNOTE_TIMEOUT_SECONDS", "30"))
KIDSNOTE_PAGE_SIZE = int(os.environ.get("KIDSNOTE_PAGE_SIZE", "50"))

# ---- DB 암호화 ---------------------------------------------------------------
# NAS 비밀번호·공유 링크·세션처럼 DB 가 새어도 쓰이면 안 되는 값을 이 키로 암호화한다 (apps/photos/crypto.py).
# DB 와 따로 보관한다 (쿠버네티스 Secret 등). 여러 개면 쉼표로 — 첫 키로 쓰고, 모두로 읽는다 (키 바꾸기).
FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEYS")

APP_VERSION = os.environ.get("APP_VERSION", "dev")
APP_RELEASED_AT = os.environ.get("APP_RELEASED_AT", "")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "apps": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
