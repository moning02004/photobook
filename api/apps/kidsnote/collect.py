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
STALE = timedelta(minutes=10)   # 표시가 이만큼 끊기면 돌던 서버가 내려간 것 → 다시 줄 세운다
QUIET = timedelta(minutes=3)    # 중단을 눌렀는데 이만큼 조용하면 기다리지 않고 바로 멈춤으로


def settle_stops() -> int:
    """중단을 눌렀는데 맡은 일꾼이 없는(서버를 다시 띄워 끊긴) 수집은 바로 '중단했어요'로"""
    now = timezone.now()
    rows = list(Collection.objects.filter(status=Collection.RUNNING, stop_requested=True, heartbeat_at__lt=now - QUIET)
                .values_list("id", "source_id"))
    for cid, sid in rows:
        if Collection.objects.filter(id=cid, status=Collection.RUNNING).update(status=Collection.STOPPED, finished_at=now):
            Source.objects.filter(id=sid, sync_status="running", sync_started_at__lt=now - QUIET).update(sync_status="idle")
    return len(rows)


def _storage_error(e: Exception) -> bool:
    from botocore.exceptions import BotoCoreError, ClientError
    return isinstance(e, (BotoCoreError, ClientError, OSError))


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

    last_beat = [timezone.now()]

    def should_stop() -> bool:  # 1분 쉬는 동안에도 3초마다 불린다 → 살아 있다는 표시도 여기서
        t = timezone.now()
        if t - last_beat[0] > timedelta(seconds=20):
            last_beat[0] = t
            Collection.objects.filter(id=c.id).update(heartbeat_at=t)
            Source.objects.filter(id=source.id).update(sync_started_at=t)
        return Collection.objects.filter(id=c.id, stop_requested=True).exists()

    def progress(result, day):
        t = timezone.now()
        Collection.objects.filter(id=c.id).update(notes=result.notes, photos=result.added, current_date=day, heartbeat_at=t)
        Source.objects.filter(id=source.id).update(sync_started_at=t)

    nas_warning = [""]

    def to_nas():  # NAS 는 곁일: 실패해도 수집은 계속 (못 올린 것은 다음에 이어서)
        account = KidsnoteAccount.objects.filter(group_id=source.group_id).first()
        if not account:
            return
        try:
            nas_warning[0] = kidsnote_nas.save(account, source) or nas_warning[0]
        except Exception:
            log.exception("키즈노트 수집 %s: NAS 올리기 실패", c.id)
            nas_warning[0] = "NAS 에 다 올리지 못했어요. 다음에 이어서 올려요."

    status, error = Collection.DONE, ""
    try:
        result = kidsnote_sync.run(source, start=c.start, end=c.end, full=True, after_entry=to_nas,
                                   should_stop=should_stop, progress=progress)
        to_nas()
        status, error = (Collection.STOPPED if result.stopped else Collection.DONE), result.warning or nas_warning[0]
        Collection.objects.filter(id=c.id).update(notes=result.notes, photos=result.added)
        KidsnoteAccount.objects.filter(group_id=source.group_id).update(last_ok_at=timezone.now(), last_error="")
    except KidsnoteError as e:
        status, error = Collection.FAILED, str(e)
        KidsnoteAccount.objects.filter(group_id=source.group_id).update(last_error=str(e)[:300])
    except Exception as e:
        log.exception("키즈노트 수집 %s 실패", c.id)
        status, error = Collection.FAILED, "수집하지 못했어요. 다시 해 주세요."
        if _storage_error(e):
            error = "사진 저장소가 잠시 응답하지 않아 멈췄어요. 조금 뒤 다시 수집하면 받은 것은 건너뛰고 이어서 해요."
    finally:
        Collection.objects.filter(id=c.id).update(status=status, error=error[:300], finished_at=timezone.now())
        Source.objects.filter(id=source.id).update(sync_status="idle")
    return True
