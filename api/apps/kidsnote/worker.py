"""키즈노트 전용 일꾼: API 서버 프로세스 안의 스레드 하나가 1분마다 가져올 때가 된 아이를 본다.

알림장 사이를 1분씩 쉬어 처음 가져오기는 몇 시간 걸릴 수 있어서, 포토북 일꾼(jobs)이나 tick 에서 돌리지 않는다.
API 를 여러 개 띄워도 sync.sync 의 한 줄 UPDATE 맡기 + 글마다 남기는 표시(sync_started_at) 로 한 아이는 하나만 맡는다.
"""
import logging
import os
import sys
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections
from django.db.models import Q
from django.utils import timezone

log = logging.getLogger(__name__)
CHECK_EVERY = 60
_started = False
_lock = threading.Lock()


def due():
    """가져올 때가 된 키즈노트 모음: 한 번도 안 했거나(새로 넣음·'다시 확인') 간격이 지난 것"""
    from apps.photos.models import Source
    now = timezone.now()
    slow = now - timedelta(minutes=settings.KIDSNOTE_INTERVAL_MINUTES or 360)
    # 도는 중인데 표시가 15분 넘게 없으면 맡았던 서버가 내려간 것 → 다시
    free = ~Q(sync_status="running") | Q(sync_started_at__lt=now - timedelta(minutes=15))
    return Source.objects.filter(kind=Source.KIDSNOTE).filter(free).filter(Q(synced_at__isnull=True) | Q(synced_at__lt=slow))


def run_once() -> int:
    """관리자가 시작한 수집 먼저 (하나씩), 그다음 자동 확인"""
    from apps.kidsnote import collect
    from apps.kidsnote.models import Collection
    from apps.photos import sync
    collect.settle_stops()
    collect.requeue_stale()
    for cid in list(Collection.objects.filter(status=Collection.PENDING).order_by("created_at").values_list("id", flat=True)):
        collect.run(cid)
    total = 0
    for sid in list(due().values_list("id", flat=True)):
        total += sync.sync(sid)
    return total


def _loop():
    time.sleep(15)  # 서버가 다 뜬 뒤에
    while True:
        try:
            close_old_connections()
            run_once()
        except Exception:
            log.exception("키즈노트 일꾼 실패")
        time.sleep(CHECK_EVERY)


def start() -> None:
    """서버 프로세스에서만 (manage.py 명령·테스트에서는 띄우지 않는다)"""
    global _started
    if not settings.KIDSNOTE_WORKER:
        return
    argv = " ".join(sys.argv)
    is_server = "gunicorn" in argv or "uvicorn" in argv or ("runserver" in argv and os.environ.get("RUN_MAIN") == "true")
    if not is_server:
        return
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, name="kidsnote-worker", daemon=True).start()
