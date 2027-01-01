"""사진 파일 보관: 바깥 S3 호환 버킷(운영) 또는 이 서버 폴더(개발). DB 에는 키(경로)만 남긴다.

환경변수 (settings/base.py):
  STORAGE_BACKEND        s3 | local
  S3_ENDPOINT_URL        서버가 버킷에 닿는 주소. AWS S3 면 비움 (예: http://rustfs:9000, https://<id>.r2.cloudflarestorage.com)
  S3_PUBLIC_ENDPOINT_URL STORAGE_PROXY=0 일 때 휴대폰에 줄 서명 주소의 호스트 (비우면 S3_ENDPOINT_URL)
  S3_REGION / S3_BUCKET / S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY / S3_PREFIX
  STORAGE_PROXY          1 이면 /api/files/<키>?exp&sig 로 이 서버를 거쳐 준다 (기본, 버킷을 바깥에 안 열어도 됨)
"""
import functools
import hashlib
import hmac
import time
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlencode

from django.conf import settings

DAY = 86400


def _full_key(key: str) -> str:
    prefix = settings.S3_PREFIX
    return f"{prefix}/{key}" if prefix else key


@lru_cache
def _client(public: bool = False):
    import boto3
    from botocore.config import Config

    endpoint = (settings.S3_PUBLIC_ENDPOINT_URL if public else None) or settings.S3_ENDPOINT_URL
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=settings.S3_REGION,
        aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
        aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
        # RustFS·MinIO 는 경로 방식 주소를 쓴다
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, connect_timeout=5,
                      read_timeout=60, retries={"mode": "standard", "max_attempts": 8}),
    )


def _local_path(key: str) -> Path:
    root = Path(settings.LOCAL_STORAGE_ROOT).resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError("잘못된 파일 경로")
    return path


class StorageError(Exception):
    """사진 저장소에 쓰지 못함 — 대개 설정(키·버킷·주소) 문제라 사람에게 그대로 보여 준다"""


@contextmanager
def _writing():
    from botocore.exceptions import BotoCoreError, ClientError
    try:
        yield
    except ClientError as e:
        code = (e.response.get("Error") or {}).get("Code", "")
        hint = {"InvalidAccessKeyId": "S3_ACCESS_KEY_ID 를 확인해 주세요.",
                "SignatureDoesNotMatch": "S3_SECRET_ACCESS_KEY 를 확인해 주세요.",
                "NoSuchBucket": f"버킷 '{settings.S3_BUCKET}' 이 없어요. S3_BUCKET 을 확인해 주세요.",
                "AccessDenied": "이 키에 버킷 쓰기 권한이 없어요."}.get(code, "S3 설정을 확인해 주세요.")
        raise StorageError(f"사진 저장소(S3)에 쓰지 못했어요 ({code or 'error'}). {hint}") from e
    except BotoCoreError as e:
        raise StorageError(f"사진 저장소(S3)에 닿지 않아요 ({e.__class__.__name__}). S3_ENDPOINT_URL 을 확인해 주세요.") from e


def put_bytes(key: str, data: bytes, content_type: str) -> None:
    if settings.STORAGE_BACKEND == "s3":
        with _writing():
            _client().put_object(Bucket=settings.S3_BUCKET, Key=_full_key(key), Body=data, ContentType=content_type,
                                 CacheControl="private, max-age=31536000, immutable")
        return
    path = _local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def get_bytes(key: str) -> bytes:
    if settings.STORAGE_BACKEND == "s3":
        return _client().get_object(Bucket=settings.S3_BUCKET, Key=_full_key(key))["Body"].read()
    return _local_path(key).read_bytes()


def open_stream(key: str):
    """(조각 반복자, 크기, content-type)"""
    if settings.STORAGE_BACKEND == "s3":
        obj = _client().get_object(Bucket=settings.S3_BUCKET, Key=_full_key(key))
        return obj["Body"].iter_chunks(256 * 1024), obj.get("ContentLength"), obj.get("ContentType")
    path = _local_path(key)

    def chunks():
        with path.open("rb") as f:
            while chunk := f.read(256 * 1024):
                yield chunk

    return chunks(), path.stat().st_size, content_type_of(key)


TYPES = {".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".heic": "image/heic",
         ".zip": "application/zip"}


def content_type_of(key: str) -> str:
    return next((t for ext, t in TYPES.items() if key.lower().endswith(ext)), "application/octet-stream")


def put_file(key: str, path, content_type: str) -> None:
    """큰 파일(zip)을 디스크에서 그대로 올린다 (메모리에 다 올리지 않게)"""
    if settings.STORAGE_BACKEND == "s3":
        from boto3.exceptions import S3UploadFailedError
        try:
            with _writing():
                _client().upload_file(str(path), settings.S3_BUCKET, _full_key(key), ExtraArgs={"ContentType": content_type})
        except S3UploadFailedError as e:
            raise StorageError(f"사진 저장소(S3)에 올리지 못했어요. S3 설정을 확인해 주세요. ({e})"[:300]) from e
        return
    import shutil
    target = _local_path(key)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target)


def delete(key: str) -> None:
    if not key:
        return
    try:
        if settings.STORAGE_BACKEND == "s3":
            _client().delete_object(Bucket=settings.S3_BUCKET, Key=_full_key(key))
        else:
            _local_path(key).unlink(missing_ok=True)
    except Exception:  # 파일 지우기 실패로 기록 삭제를 막지 않는다
        pass


def check() -> str:
    """저장소에 실제로 쓰고·읽고·지울 수 있는지 (관리 명령 check_external). 권한 문제를 첫 사진 전에 찾는다"""
    key = f"_check/{uuid.uuid4().hex}.txt"
    body = b"photobook storage check"
    put_bytes(key, body, "text/plain")
    try:
        if get_bytes(key) != body:
            raise RuntimeError("쓴 내용과 읽은 내용이 달라요")
    finally:
        delete(key)
    if settings.STORAGE_BACKEND != "s3":
        return f"local: {settings.LOCAL_STORAGE_ROOT} (쓰기·읽기·지우기)"
    return f"s3: {settings.S3_ENDPOINT_URL or 'aws'} / {settings.S3_BUCKET} (쓰기·읽기·지우기)"


# ---- 주소 ---------------------------------------------------------------------

def _sig(key: str, exp: int) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"file|{key}|{exp}".encode(), hashlib.sha256).hexdigest()[:40]


def signature_ok(key: str, exp: int, sig: str) -> bool:
    return exp >= time.time() and hmac.compare_digest(_sig(key, exp), sig)


@functools.lru_cache(maxsize=8192)
def _presigned(key: str, exp: int) -> str:
    """S3 서명 주소는 만들 때 시각이 들어가 부를 때마다 달라진다 → 같은 날(exp)에는 처음 만든 주소를 다시 써서 캐시가 듣게"""
    return _client(public=True).generate_presigned_url(
        "get_object", Params={"Bucket": settings.S3_BUCKET, "Key": _full_key(key)}, ExpiresIn=exp - int(time.time()))


def url_for(key: str | None) -> str | None:
    """사진 주소. 만료는 하루 단위로 맞춰 같은 날에는 같은 주소 → 브라우저가 캐시를 쓴다 (최소 하루는 유효)"""
    if not key:
        return None
    exp = (int(time.time()) // DAY + 2) * DAY
    if settings.STORAGE_BACKEND == "s3" and not settings.STORAGE_PROXY:
        return _presigned(key, exp)
    return f"/api/files/{quote(key)}?{urlencode({'exp': exp, 'sig': _sig(key, exp)})}"
