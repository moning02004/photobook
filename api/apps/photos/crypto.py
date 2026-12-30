"""DB 필드 암호화. DB 가 통째로 새어도 NAS 비밀번호·공유 링크·NAS 세션은 읽히지 않게 한다.

키는 FIELD_ENCRYPTION_KEYS (DB 와 따로, 쿠버네티스 Secret 등). Fernet(AES-128-CBC + HMAC-SHA256).
여러 키면 첫 키로 쓰고 모두로 읽는다 → 새 키를 앞에 넣고 `manage.py rotate_keys` 로 다시 쓴 뒤 옛 키를 뺀다.
개발·테스트에서 키가 없으면 SECRET_KEY 에서 키를 만든다 (운영 설정은 키를 꼭 요구한다).

새 키 만들기: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
import base64
import hashlib
import hmac
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.db import models

PREFIX = "enc1:"


@lru_cache
def _fernet() -> MultiFernet:
    keys = list(settings.FIELD_ENCRYPTION_KEYS)
    if not keys:
        keys = [base64.urlsafe_b64encode(hashlib.sha256(f"field|{settings.SECRET_KEY}".encode()).digest()).decode()]
    return MultiFernet([Fernet(k.encode() if isinstance(k, str) else k) for k in keys])


def encrypt(value: str) -> str:
    if not value:
        return ""
    return PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    if not value:
        return ""
    if not value.startswith(PREFIX):
        return value  # 암호화 전에 들어간 값 (rotate_keys 가 다시 쓴다)
    try:
        return _fernet().decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        raise ValueError("암호화된 값을 풀지 못했어요. FIELD_ENCRYPTION_KEYS 를 확인하세요.") from None


def rotate(value: str) -> str:
    if not value:
        return ""
    if not value.startswith(PREFIX):
        return encrypt(value)
    return PREFIX + _fernet().rotate(value[len(PREFIX):].encode()).decode()


def blind_index(value: str) -> str:
    """암호화한 값으로 같은 것 찾기 (같은 공유 링크를 두 번 넣지 않게). 키로 섞은 해시라 원래 값을 되돌릴 수 없다"""
    # 첫 키(지금 쓰는 키)로 — rotate_keys 가 이 키로 다시 만들고, 옛 키를 빼도 그대로 맞는다
    key = hashlib.sha256(f"index|{(settings.FIELD_ENCRYPTION_KEYS or [settings.SECRET_KEY])[0]}".encode()).digest()
    return hmac.new(key, value.strip().encode(), hashlib.sha256).hexdigest()[:40]


class EncryptedTextField(models.TextField):
    """DB 에는 enc1:… 로, 파이썬에서는 평문으로. 검색·정렬은 못 한다 (필요하면 blind_index)."""

    def from_db_value(self, value, expression, connection):
        return decrypt(value) if value else (value or "")

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return encrypt(value) if value else ""
