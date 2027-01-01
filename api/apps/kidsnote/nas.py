"""가져온 키즈노트 사진을 NAS 의 '키즈노트' 앨범에 넣는다 (있으면 거기에, 없으면 만들어서).

1. 아직 안 올린 사진 원본을 개인 공간 /home/Photos/키즈노트/<아이 이름>/ 에 올린다 (File Station).
2. LINK_AFTER 초 뒤(색인할 틈을 준다) 그 폴더의 사진 번호를 파일 이름으로 찾는다. 아직 색인 전인 것은 다시 그만큼 뒤에.
3. 앨범을 이름으로 찾거나 만들고, 아직 안 넣은 사진을 넣는다.
서버가 그사이 다시 켜져 예약이 사라져도 tick(15분마다)이 남은 것을 넣는다.
"""
import logging
import threading
from pathlib import Path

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


def save(account: KidsnoteAccount, source: Source) -> str:
    """올리기만 하고 앨범에 넣기는 LINK_AFTER 뒤로 예약한다. 경고 한 줄 (없으면 빈 문자열). NAS 가 없거나 끄면 아무것도 안 한다"""
    if account.nas_save == KidsnoteAccount.NAS_OFF:
        return ""
    nas = nas_of(source.group_id)
    if nas is None:
        return ""
    client = nas.client()
    rel = f"/{_safe(account.nas_album_name)}/{_safe(source.name)}"
    folder = ROOT + rel
    todo = Photo.objects.filter(source=source, nas_file="", note__isnull=False).exclude(original_key="")
    if account.nas_save == KidsnoteAccount.NAS_ALBUMS:
        todo = todo.filter(note__kind=Note.ALBUM)
    try:
        for p in todo.select_related("note").order_by("taken_at")[:UPLOAD_BATCH]:
            ext = Path(p.original_key).suffix or ".jpg"
            name = f"{p.note.date:%Y-%m-%d}_{p.note.kind}_{p.id}{ext}"
            client.upload(folder, name, storage.get_bytes(p.original_key))
            Photo.objects.filter(id=p.id).update(nas_file=f"{folder}/{name}")
    except SynologyError as e:
        log.warning("키즈노트 → NAS 실패: %s", e)
        return f"NAS '{account.nas_album_name}' 앨범에 넣지 못했어요: {e}"[:300]
    if pending(source):
        schedule_link(source.id)
    return ""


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
        if folder_id:
            by_name = {Path(f).name: pid for f, pid in waiting.items()}
            for it in client.iter_items(folder_id=folder_id):
                if it.filename in by_name:
                    Photo.objects.filter(id=by_name[it.filename]).update(nas_item_id=it.id)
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
        else:
            album_id = client.create_album(account.nas_album_name, ids)
        KidsnoteAccount.objects.filter(id=account.id).update(nas_album_id=album_id)
        account.nas_album_id = album_id
    Photo.objects.filter(id__in=[pid for pid, _ in ready]).update(nas_in_album=True)
