"""가져온 키즈노트 사진을 NAS 의 '키즈노트' 앨범에 넣는다 (있으면 거기에, 없으면 만들어서).

1. 아직 안 올린 사진 원본을 개인 공간 /home/Photos/키즈노트/<아이 이름>/ 에 올린다 (File Station).
2. LINK_AFTER 초 뒤(색인할 틈을 준다) 그 폴더의 사진 번호를 파일 이름으로 찾는다. 아직 색인 전인 것은 다시 그만큼 뒤에.
3. 앨범을 이름으로 찾거나 만들고, 아직 안 넣은 사진을 넣는다.
서버가 그사이 다시 켜져 예약이 사라져도 tick(15분마다)이 남은 것을 넣는다.
"""
import logging
import threading
from datetime import datetime, timedelta
from pathlib import Path

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from PIL import Image

from apps.files import storage
from apps.kidsnote.models import KidsnoteAccount
from apps.photos.models import Note, Photo, Source
from apps.synology.client import SynologyError
from apps.synology.models import nas_of

log = logging.getLogger(__name__)
ROOT = "/home/Photos"   # File Station 경로 — Synology Photos 개인 공간의 맨 위
UPLOAD_BATCH = 300      # 한 번 확인에 올리는 수 (나머지는 다음에)
LINK_AFTER = 10         # 올리고 앨범에 넣기까지 기다리는 초
LINK_TRIES = 30         # 색인 전이면 LINK_AFTER 마다 다시 보는 횟수 (약 5분, 그 뒤는 tick 이)


def _safe(text: str) -> str:
    return "".join(c for c in text if c not in '\\/:*?"<>|').strip()[:40] or "아이"


def save(account: KidsnoteAccount, source: Source, should_stop=None) -> str:
    """올리기만 하고 앨범에 넣기는 LINK_AFTER 뒤로 예약한다. 경고 한 줄 (없으면 빈 문자열). NAS 가 없거나 끄면 아무것도 안 한다"""
    if account.nas_save == KidsnoteAccount.NAS_OFF:
        return ""
    nas = nas_of(source.group_id)
    if nas is None:
        return ""
    client = nas.client()
    rel = f"/{_safe(account.nas_album_name)}/{_safe(source.name)}"
    folder = ROOT + rel
    todo = targets(account, Photo.objects.filter(source=source)).filter(nas_file="")
    try:
        for p in todo.select_related("note").order_by("taken_at")[:UPLOAD_BATCH]:
            if should_stop and should_stop():
                break
            ext = Path(p.original_key).suffix or ".jpg"
            name = f"{p.note.date:%Y-%m-%d}_{p.note.kind}_{p.id}{ext}"
            try:
                data = storage.get_bytes(p.original_key)
            except Exception as e:  # 사진 저장소가 잠깐 안 될 때: 이번엔 여기까지, 다음 확인·수집 때 이어서
                log.warning("키즈노트 → NAS: 사진 저장소에서 %s 을 읽지 못함 (%s)", p.id, e.__class__.__name__)
                return "사진 저장소가 잠시 응답하지 않아 NAS 에 다 올리지 못했어요. 다음에 이어서 올려요."
            client.upload(folder, name, with_date(data, p.taken_at), mtime=p.taken_at)
            Photo.objects.filter(id=p.id).update(nas_file=f"{folder}/{name}")
    except SynologyError as e:
        log.warning("키즈노트 → NAS 실패: %s", e)
        return f"NAS '{account.nas_album_name}' 앨범에 넣지 못했어요: {e}"[:300]
    if pending(source):
        schedule_link(source.id)
    return ""


def with_date(data: bytes, taken: datetime | None) -> bytes:
    """키즈노트 사진은 찍은 날짜(EXIF)가 빠져 있는 일이 많다. 그러면 Synology Photos 가 올린 날로 보여 주니
    JPEG 에 EXIF 가 없을 때만 찍은 날짜를 넣는다 (다시 압축하지 않고 머리에 끼우기만). 이미 있거나 JPEG 가 아니면 그대로"""
    if not taken or data[:2] != b"\xff\xd8" or _has_exif(data):
        return data
    exif = Image.Exif()
    stamp = timezone.localtime(taken).strftime("%Y:%m:%d %H:%M:%S")
    exif[0x0132] = stamp                                   # DateTime
    exif.get_ifd(0x8769).update({0x9003: stamp, 0x9004: stamp})  # DateTimeOriginal, DateTimeDigitized
    body = exif.tobytes()
    if not body.startswith(b"Exif\x00\x00"):
        body = b"Exif\x00\x00" + body
    if len(body) + 2 > 0xFFFF:
        return data
    return data[:2] + b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body + data[2:]


def _has_exif(data: bytes) -> bool:
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\x00\x00":
            return True
        if marker in (0xDA, 0xD9):  # 그림 시작: 머리 끝
            return False
        i += 2 + size
    return False


def targets(account: KidsnoteAccount, photos):
    """NAS 에 올릴 사진 (설정에 따라 앨범 사진만 또는 알림장 사진까지)"""
    photos = photos.filter(note__isnull=False).exclude(original_key="")
    if account.nas_save == KidsnoteAccount.NAS_ALBUMS:
        photos = photos.filter(note__kind=Note.ALBUM)
    return photos


# ---- 관리자 페이지의 'NAS 에 올리기' ---------------------------------------------------

STALE = timedelta(minutes=15)


def status(account: KidsnoteAccount) -> dict:
    from django.db.models import Count
    base = targets(account, Photo.objects.filter(source__group_id=account.group_id, source__kind=Source.KIDSNOTE))
    c = base.aggregate(total=Count("id"), uploaded=Count("id", filter=~Q(nas_file="")),
                       in_album=Count("id", filter=Q(nas_in_album=True)))
    running = bool(account.nas_started_at and account.nas_started_at > timezone.now() - STALE)
    return c | {"running": running, "stop_requested": account.nas_stop_requested, "error": account.nas_error,
                "finished_at": account.nas_finished_at.isoformat() if account.nas_finished_at else None,
                "folder": f"{ROOT}/{_safe(account.nas_album_name)}"}


def start_upload(account: KidsnoteAccount, *, redo: bool = False, delete_album: bool = False) -> bool:
    """맡을 수 있으면 True (이미 도는 중이면 False). 일은 따로 된 스레드에서 (포토북 일꾼을 막지 않게)"""
    now = timezone.now()
    took = KidsnoteAccount.objects.filter(id=account.id).filter(
        Q(nas_started_at__isnull=True) | Q(nas_started_at__lt=now - STALE)).update(
        nas_started_at=now, nas_error="", nas_stop_requested=False)
    if not took:
        return False
    transaction.on_commit(lambda: threading.Thread(target=upload_all, args=(account.id, redo, delete_album),
                                                   daemon=True, name="kidsnote-nas").start())
    return True


QUIET = timedelta(minutes=3)  # 중단을 눌렀는데 이만큼 소식이 없으면 (서버를 다시 띄워 끊김) 바로 멈춤으로


def request_stop(account: KidsnoteAccount) -> None:
    now = timezone.now()
    KidsnoteAccount.objects.filter(id=account.id, nas_started_at__isnull=False).update(nas_stop_requested=True)
    KidsnoteAccount.objects.filter(id=account.id, nas_started_at__lt=now - QUIET).update(
        nas_started_at=None, nas_finished_at=now)


def _stopper(account_id: int):
    """중단을 눌렀는지 (살아 있다는 표시도 20초마다 남긴다)"""
    last = [timezone.now()]

    def stop() -> bool:
        t = timezone.now()
        if t - last[0] > timedelta(seconds=20):
            last[0] = t
            KidsnoteAccount.objects.filter(id=account_id, nas_started_at__isnull=False).update(nas_started_at=t)
        return KidsnoteAccount.objects.filter(id=account_id, nas_stop_requested=True).exists()
    return stop


def upload_all(account_id: int, redo: bool = False, delete_album: bool = False) -> None:
    from django.db import close_old_connections
    close_old_connections()
    account = KidsnoteAccount.objects.get(id=account_id)
    error = ""
    stop = _stopper(account_id)
    try:
        nas = nas_of(account.group_id)
        if nas is None:
            raise SynologyError("NAS 연결이 없어요. 설정에서 NAS 를 먼저 연결해 주세요.")
        if redo:
            if delete_album:
                client = nas.client()
                album_id = account.nas_album_id or client.find_album(account.nas_album_name)
                if album_id:
                    try:
                        client.delete_album(album_id)
                        log.info("키즈노트 NAS 앨범 %s 지움", album_id)
                    except SynologyError as e:
                        log.warning("키즈노트 NAS 앨범을 지우지 못함: %s", e)  # 이미 지웠으면 그냥 간다
            Photo.objects.filter(source__group_id=account.group_id, source__kind=Source.KIDSNOTE).update(
                nas_file="", nas_item_id=None, nas_in_album=False)
            KidsnoteAccount.objects.filter(id=account.id).update(nas_album_id=None)
            account.nas_album_id = None
        if account.nas_save == KidsnoteAccount.NAS_OFF:
            raise SynologyError("NAS 에 넣지 않기로 돼 있어요.")
        for source in Source.objects.filter(group_id=account.group_id, kind=Source.KIDSNOTE):
            left = targets(account, Photo.objects.filter(source=source)).filter(nas_file="")
            remaining = left.count()
            while remaining and not stop():
                if warning := save(account, source, should_stop=stop):
                    error = warning
                    break
                KidsnoteAccount.objects.filter(id=account.id).update(nas_started_at=timezone.now())  # 아직 하는 중
                now_left = left.count()
                if now_left >= remaining:  # 더 줄지 않으면 (올릴 수 없는 사진) 멈춘다
                    break
                remaining = now_left
            if error or stop():
                break
        if not error and not stop():
            error = _link_now(account, stop)
    except SynologyError as e:
        error = str(e)[:300]
    except Exception:
        log.exception("키즈노트 NAS 올리기 실패")
        error = "NAS 에 올리지 못했어요. 다시 해 주세요."
    finally:
        KidsnoteAccount.objects.filter(id=account_id).update(nas_started_at=None, nas_finished_at=timezone.now(),
                                                             nas_error=error[:300])


def _link_now(account: KidsnoteAccount, stop=lambda: False) -> str:
    """관리자가 누른 올리기: 앨범 넣기까지 여기서 (NAS 색인을 10초마다 약 5분 기다린다). 문제는 한 줄로"""
    import time
    nas = nas_of(account.group_id)
    sources = list(Source.objects.filter(group_id=account.group_id, kind=Source.KIDSNOTE))
    for _ in range(LINK_TRIES):
        waiting = [s for s in sources if pending(s)]
        if not waiting or stop():
            return ""
        for _ in range(LINK_AFTER):
            if stop():
                return ""
            time.sleep(1)
        KidsnoteAccount.objects.filter(id=account.id).update(nas_started_at=timezone.now())
        account.refresh_from_db()
        for s in waiting:
            try:
                _link(nas.client(), account, s, f"/{_safe(account.nas_album_name)}/{_safe(s.name)}")
            except SynologyError as e:
                log.warning("키즈노트 → NAS 앨범 넣기 실패 (%s): %s", s.name, e)
                return f"'{account.nas_album_name}' 앨범에 넣지 못했어요: {e}"[:300]
    left = sum(Photo.objects.filter(source=s, nas_in_album=False).exclude(nas_file="").count() for s in sources)
    return f"NAS 가 아직 {left}장을 색인하지 않아 앨범에 못 넣었어요. 색인이 끝나면 자동으로 넣어요 (15분마다)." if left else ""


def pending(source: Source) -> bool:
    return Photo.objects.filter(source=source, nas_in_album=False).exclude(nas_file="").exists()


_scheduled: set[int] = set()   # 예약이 걸려 있는 모음 (알림장마다 올려도 예약은 하나만)
_scheduled_lock = threading.Lock()


def schedule_link(source_id: int, tries: int = LINK_TRIES) -> None:
    from apps.photos import jobs
    with _scheduled_lock:
        if source_id in _scheduled:
            return
        _scheduled.add(source_id)
    jobs.later(LINK_AFTER, _scheduled_link, source_id, tries)


def _scheduled_link(source_id: int, tries: int) -> None:
    with _scheduled_lock:
        _scheduled.discard(source_id)
    link_source(source_id, tries)


def link_source(source_id: int, tries: int = 0) -> None:
    """올려 둔 사진을 '키즈노트' 앨범에 넣기 (키즈노트에는 묻지 않는다 — NAS 만)"""
    from django.db import close_old_connections
    close_old_connections()
    source = Source.objects.filter(id=source_id, kind=Source.KIDSNOTE).first()
    account = KidsnoteAccount.objects.filter(group_id=source.group_id).first() if source else None
    nas = nas_of(source.group_id) if source else None
    if not (source and account and nas) or account.nas_save == KidsnoteAccount.NAS_OFF:
        return
    try:
        _link(nas.client(), account, source, f"/{_safe(account.nas_album_name)}/{_safe(source.name)}")
    except SynologyError as e:
        log.warning("키즈노트 → NAS 앨범 넣기 실패: %s", e)
        Source.objects.filter(id=source.id).update(sync_error=f"NAS '{account.nas_album_name}' 앨범에 넣지 못했어요: {e}"[:300])
    if tries > 1 and pending(source):
        schedule_link(source.id, tries - 1)  # 아직 색인 전인 것


def link_pending() -> int:
    """tick 에서: 앨범에 아직 못 넣은 사진이 있는 키즈노트 모음 (예약이 사라졌을 때를 위해)"""
    ids = list(Photo.objects.filter(source__kind=Source.KIDSNOTE, nas_in_album=False).exclude(nas_file="")
               .values_list("source_id", flat=True).distinct())
    for sid in ids:
        link_source(sid)
    return len(ids)


def _link(client, account: KidsnoteAccount, source: Source, rel: str) -> None:
    waiting = dict(Photo.objects.filter(source=source, nas_item_id__isnull=True).exclude(nas_file="")
                   .values_list("nas_file", "id"))
    if waiting:
        folder_id = client.folder_id(rel)
        found = 0
        if folder_id:
            by_name = {Path(f).name: pid for f, pid in waiting.items()}
            for it in client.iter_items(folder_id=folder_id):
                if it.filename in by_name:
                    Photo.objects.filter(id=by_name[it.filename]).update(nas_item_id=it.id)
                    found += 1
        log.info("키즈노트 → NAS %s: 폴더 %s (번호 %s), 기다리는 %d장 중 색인된 %d장", source.name, rel, folder_id, len(waiting), found)
    ready = list(Photo.objects.filter(source=source, nas_item_id__isnull=False, nas_in_album=False)
                 .values_list("id", "nas_item_id"))
    if not ready:
        return
    ids = [i for _, i in ready]
    album_id = account.nas_album_id
    try:
        if album_id:
            client.add_to_album(album_id, ids)
    except SynologyError:
        album_id = None  # 앨범을 지웠을 수 있다 → 다시 찾거나 만든다
    if not album_id:
        album_id = client.find_album(account.nas_album_name)
        if album_id:
            client.add_to_album(album_id, ids)
            log.info("키즈노트 → NAS: 있던 앨범 '%s'(%s)에 %d장", account.nas_album_name, album_id, len(ids))
        else:
            album_id = client.create_album(account.nas_album_name, ids)
            log.info("키즈노트 → NAS: 앨범 '%s'(%s)을 만들고 %d장", account.nas_album_name, album_id, len(ids))
        KidsnoteAccount.objects.filter(id=account.id).update(nas_album_id=album_id)
        account.nas_album_id = album_id
    Photo.objects.filter(id__in=[pid for pid, _ in ready]).update(nas_in_album=True)
