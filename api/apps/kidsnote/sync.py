"""키즈노트 아이 한 명(사진 모음 하나) 가져오기: 알림장·앨범 글은 Note 로, 첨부 사진은 원본째 버킷에 두고 Photo 로.

- 막히지 않게 천천히: 한 글의 사진(보통 10장 안쪽)은 한 번에 받고, 다음 글 사진까지 KIDSNOTE_ENTRY_PAUSE_SECONDS 쉰다.
  그래서 처음 가져오기는 몇 시간 걸릴 수 있다 — 전용 일꾼(apps.kidsnote.worker)이 맡고, 받은 사진은 바로 보인다.
- 처음엔 끝까지, 다음부터는 최신순으로 보다가 바뀌지 않은 글이 STOP_AFTER 개 이어지면 멈춘다.
- 글이 고쳐졌으면(수정 시각·댓글 수) 본문을 바꾸고 새로 붙은 사진만 받는다.
- 동영상은 받지 않는다 (포토북은 사진만).
- 그 뒤 NAS 의 '키즈노트' 앨범에 넣기 (apps.kidsnote.nas).
"""
import hashlib
import logging
import time as clock
import uuid
from collections import Counter
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.files import images, storage
from apps.kidsnote.client import Child, Entry, KidsnoteError
from apps.kidsnote.models import kidsnote_of
from apps.photos.models import Note, Photo, Source

log = logging.getLogger(__name__)
KST = ZoneInfo("Asia/Seoul")
STOP_AFTER = 30


def media_key(url: str, media_id: int) -> int:
    """사진 번호 (키즈노트가 번호를 안 주면 주소에서 만든 고정 번호)"""
    if media_id:
        return media_id
    path = url.split("?", 1)[0]
    return int(hashlib.sha1(path.encode()).hexdigest()[:15], 16)


def run(source: Source, after_entry=None) -> tuple[int, str]:
    """(새로 받은 사진 수, 사용자에게 보일 경고 — 없으면 빈 문자열). 계정·연결 문제는 KidsnoteError.
    after_entry(): 사진을 받은 글 하나가 끝날 때마다 (NAS 에 바로 올리기)"""
    account = kidsnote_of(source.group_id)
    if account is None:
        raise KidsnoteError("키즈노트 연결이 없어요. 설정에서 다시 연결해 주세요.")
    client = account.client()
    child = Child(id=int(source.child_id or 0), name=source.name, enrollment=source.enrollment_id)
    known = {(k, e): (nid, m) for nid, k, e, m in
             Note.objects.filter(source=source).values_list("id", "kind", "external_id", "modified")}
    have = set(Photo.objects.filter(source=source, external_id__isnull=False).values_list("external_id", flat=True))
    first_run = not known
    added, failures = 0, []
    last_batch = 0.0  # 마지막으로 사진을 받은 때 (monotonic)
    for entries in (client.reports(child), client.albums(child)):
        same_streak = 0
        for e in entries:
            old = known.get((e.kind, e.id))
            missing = [m for m in e.images if media_key(m.url, m.id) not in have]
            if old and old[1] == e.modified and not missing:
                same_streak += 1
                if not first_run and same_streak >= STOP_AFTER:
                    break
                continue
            same_streak = 0
            # 맡고 있다는 표시 (오래 걸려도 다른 일꾼이 같은 아이를 또 가져오지 않게)
            Source.objects.filter(id=source.id).update(sync_started_at=timezone.now())
            note = _save_note(source, e, old[0] if old else None)
            if missing:
                gap = settings.KIDSNOTE_ENTRY_PAUSE_SECONDS - (clock.monotonic() - last_batch)
                if last_batch and gap > 0:
                    clock.sleep(gap)
                last_batch = clock.monotonic()
            for m in missing:
                key = media_key(m.url, m.id)
                try:
                    _save_photo(source, note, e, client.download(m.url), m.filename, key)
                    have.add(key)
                    added += 1
                except (KidsnoteError, images.BadImage) as err:
                    log.warning("키즈노트 사진 %s 실패: %s", key, err)
                    failures.append(str(err) if isinstance(err, KidsnoteError) else "사진 파일을 읽지 못했어요.")
            if missing and after_entry:
                after_entry()
            # 이미 있던 사진이 다른 글에 붙어 있었으면 (같은 사진을 앨범·알림장에 같이 올리는 일) 처음 글 그대로 둔다
    warning = ""
    if failures:
        reason, _ = Counter(failures).most_common(1)[0]
        warning = f"키즈노트 사진 {len(failures)}장을 받지 못했어요 ({reason}). 다음 확인 때 다시 받아요."[:300]
    return added, warning


def _save_note(source: Source, e: Entry, note_id: int | None) -> Note:
    values = {"date": e.date, "title": e.title, "content": e.content, "author": e.author, "modified": e.modified}
    if note_id:
        Note.objects.filter(id=note_id).update(**values)
        return Note(id=note_id, source=source, kind=e.kind, external_id=e.id, **values)
    return Note.objects.create(source=source, kind=e.kind, external_id=e.id, **values)


def _save_photo(source: Source, note: Note, e: Entry, data: bytes, filename: str, key: int) -> Photo:
    p = images.process(data)
    base = f"photos/{uuid.uuid4().hex}"
    ext = (Path(filename).suffix.lower()[:6] or ".jpg") if "." in filename else ".jpg"
    storage.put_bytes(f"{base}_o{ext}", data, storage.content_type_of(ext))
    storage.put_bytes(f"{base}.webp", p.full, "image/webp")
    storage.put_bytes(f"{base}_t.webp", p.thumb, "image/webp")
    # 찍은 시각: 사진 정보가 있고 그날 언저리면 그것, 아니면 글 쓴 날 낮 12시 (선생님 폰 시계·편집 앱이 지운 경우가 많다)
    noon = datetime.combine(e.date, time(12), KST)
    taken = p.taken_at if p.taken_at and abs((p.taken_at - noon).days) <= 7 else noon
    with transaction.atomic():
        return Photo.objects.create(group_id=source.group_id, source=source, external_id=key, note_id=note.id,
                                    filename=Path(filename).name[:255] or f"kidsnote_{key}.jpg", taken_at=taken,
                                    width=p.width, height=p.height, filesize=len(data), key=f"{base}.webp",
                                    thumb_key=f"{base}_t.webp", original_key=f"{base}_o{ext}",
                                    sharpness=p.sharpness, dhash=p.dhash)
