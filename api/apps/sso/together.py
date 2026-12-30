"""투게더 푸시 빌리기: 포토북에는 푸시가 없어 투게더(같은 통합 로그인을 쓰는 가족 앱)에 알림을 부탁한다.

POST {TOGETHER_NOTIFY_URL}  (예: https://together.example.com/api/v1/linked-apps/notify)
  Authorization: Bearer {TOGETHER_NOTIFY_KEY}   ← 투게더 관리자 web /admin '연결 앱' › 포토북 › '알림 키 만들기'
  {"issuer", "subject", "title", "body", "path"}   ← 그 사람의 통합 로그인 (issuer, sub) — 투게더도 같은 값으로 사람을 안다
투게더가 그 사람 폰에 푸시를 보내고, 누르면 연결 앱(photobook://<path>)이 열린다.
통합 로그인으로 들어온 적 없는 사람(아이디·비밀번호만)이나 키가 비어 있으면 보내지 않는다. 실패해도 조용히 넘어간다.
"""
import logging

import requests
from django.conf import settings

from apps.sso.models import OidcIdentity

log = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(settings.TOGETHER_NOTIFY_URL and settings.TOGETHER_NOTIFY_KEY)


def notify(user_id: int | None, title: str, body: str, path: str = "") -> bool:
    if not enabled() or not user_id:
        return False
    ident = OidcIdentity.objects.filter(user_id=user_id).order_by("-last_login_at").first()
    if ident is None:
        return False
    try:
        r = requests.post(settings.TOGETHER_NOTIFY_URL, timeout=8,
                          headers={"Authorization": f"Bearer {settings.TOGETHER_NOTIFY_KEY}"},
                          json={"issuer": ident.issuer, "subject": ident.subject, "title": title[:60], "body": body[:200],
                                "path": path[:200]})
        if r.status_code >= 400:
            log.warning("투게더 알림 거절 %s: %s", r.status_code, r.text[:200])
            return False
        return True
    except requests.RequestException as e:
        log.warning("투게더 알림 실패: %s", e.__class__.__name__)
        return False
