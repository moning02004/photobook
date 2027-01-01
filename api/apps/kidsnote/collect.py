"""수집 한 번 돌리기 (apps.kidsnote.worker 가 부른다)."""
import logging
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.kidsnote import nas as kidsnote_nas
from apps.kidsnote import sync as kidsnote_sync
from apps.kidsnote.client import KidsnoteError
from apps.kidsnote.models import Collection, KidsnoteAccount
from apps.photos.models import Source

log = logging.getLogger(__name__)
STALE = timedelta(minutes=15)


def requeue_stale() -> None:
    """돌던 서버가 내려가 표시가 끊긴 수집은 다시 줄 세운다 (받은 사진은 건너뛰어 이어서 된다)"""
    Collection.objects.filter(status=Collection.RUNNING, heartbeat_at__lt=timezone.now() - STALE).update(status=Collection.PENDING)


def run(collection_id: int) -> bool:
    """맡아서 끝까지 (또는 중단까지). 그 아이를 다른 일이 가져오는 중이면 맡지 않고 False"""
    now = timezone.now()
    if not Collection.objects.filter(id=collection_id, status=Collection.PENDING).update(
            status=Collection.RUNNING, started_at=now, heartbeat_at=now, error=""):
        return False
    c = Collection.objects.select_related("source").get(id=collection_id)
    if c.stop_requested:
        Collection.objects.filter(id=c.id).update(status=Collection.STOPPED, finished_at=now)
        return True
    source = c.source
    free = ~Q(sync_status="running") | Q(sync_started_at__lt=now - STALE)
    if not Source.objects.filter(id=source.id).filter(free).update(sync_status="running", sync_started_at=now):
        Collection.objects.filter(id=c.id).update(status=Collection.PENDING)  # 자동 확인이 끝나면 다음에
        return False

    def should_stop() -> bool:
        return Collection.objects.filter(id=c.id, stop_requested=True).exists()

    def progress(result, day):
        t = timezone.now()
        Collection.objects.filter(id=c.id).update(notes=result.notes, photos=result.added, current_date=day, heartbeat_at=t)
        Source.objects.filter(id=source.id).update(sync_started_at=t)

    def to_nas():
        account = KidsnoteAccount.objects.filter(group_id=source.group_id).first()
        if account:
            kidsnote_nas.save(account, source)

    status, error = Collection.DONE, ""
    try:
        result = kidsnote_sync.run(source, start=c.start, end=c.end, full=True, after_entry=to_nas,
                                   should_stop=should_stop, progress=progress)
        to_nas()
        status, error = (Collection.STOPPED if result.stopped else Collection.DONE), result.warning
        Collection.objects.filter(id=c.id).update(notes=result.notes, photos=result.added)
        KidsnoteAccount.objects.filter(group_id=source.group_id).update(last_ok_at=timezone.now(), last_error="")
    except KidsnoteError as e:
        status, error = Collection.FAILED, str(e)
        KidsnoteAccount.objects.filter(group_id=source.group_id).update(last_error=str(e)[:300])
    except Exception:
        log.exception("키즈노트 수집 %s 실패", c.id)
        status, error = Collection.FAILED, "수집하지 못했어요. 다시 해 주세요."
    finally:
        Collection.objects.filter(id=c.id).update(status=status, error=error[:300], finished_at=timezone.now())
        Source.objects.filter(id=source.id).update(sync_status="idle")
    return True
