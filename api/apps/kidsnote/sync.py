"""키즈노트 아이 한 명(사진 모음 하나) 가져오기: 알림장·앨범 글은 Note 로, 첨부 사진은 원본째 버킷에 두고 Photo 로.

- 막히지 않게 천천히: 한 글의 사진(보통 10장 안쪽)은 한 번에 받고, 다음 글 사진까지 KIDSNOTE_ENTRY_PAUSE_SECONDS 쉰다.
  그래서 처음 가져오기는 몇 시간 걸릴 수 있다 — 전용 일꾼(apps.kidsnote.worker)이 맡고, 받은 사진은 바로 보인다.
- 처음엔 끝까지, 다음부터는 최신순으로 보다가 바뀌지 않은 글이 STOP_AFTER 개 이어지면 멈춘다.
- 글이 고쳐졌으면(수정 시각·댓글 수) 본문을 바꾸고 새로 붙은 사진만 받는다.
- 동영상은 받지 않는다 (포토북은 사진만).
- 그 뒤 NAS 의 '키즈노트' 앨범에 넣기 (apps.kidsnote.nas).
"""
import hashlib
import json
import logging
import time as clock
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from apps.files import images, storage
from apps.kidsnote.client import Child, Entry, KidsnoteError
from apps.kidsnote.models import kidsnote_of
from apps.photos.models import Note, Photo, Source

log = logging.getLogger(__name__)
KST = ZoneInfo("Asia/Seoul")
STOP_AFTER = 30
OLDER_STOP = 10   # 기간보다 예전 글이 이만큼 이어지면 그만 본다
AUTO_DAYS = 14  # 자동 확인이 보는 기간 (그 전은 관리자가 수집으로)


def media_key(url: str, media_id: int) -> int:
    """사진 번호 (키즈노트가 번호를 안 주면 주소에서 만든 고정 번호)"""
    if media_id:
        return media_id
    path = url.split("?", 1)[0]
    return int(hashlib.sha1(path.encode()).hexdigest()[:15], 16)


@dataclass
class Result:
    added: int = 0          # 새로 받은 사진
    notes: int = 0          # 본 글(새로 넣거나 고친 것)
    warning: str = ""       # 사용자에게 보일 한 줄 (없으면 빈 문자열)
    stopped: bool = False   # 중단 요청으로 멈춤


def run(source: Source, *, start: date | None = None, end: date | None = None, full: bool = False,
        after_entry=None, should_stop=None, progress=None) -> Result:
    """알림장·앨범을 최신순으로 본다. 계정·연결 문제는 KidsnoteError.

    start~end: 이 기간에 쓴 글만 (수집). full=False(자동 확인)면 바뀌지 않은 글이 STOP_AFTER 개 이어질 때 멈춘다.
    after_entry(): 사진을 받은 글 하나가 끝날 때마다 (NAS 에 바로 올리기)
    should_stop(): True 면 지금 글까지 하고 멈춘다 (쉬는 중에도 본다)
    progress(result, day): 글 하나를 볼 때마다 (진행 표시 · 맡고 있다는 표시)
    """
    account = kidsnote_of(source.group_id)
    if account is None:
        raise KidsnoteError("키즈노트 연결이 없어요. 설정에서 다시 연결해 주세요.")
    client = account.client()
    enrollments = _enrollments(client, source)
    known = {(k, e): (nid, m) for nid, k, e, m in
             Note.objects.filter(source=source).values_list("id", "kind", "external_id", "modified")}
    have = set(Photo.objects.filter(source=source, external_id__isnull=False).values_list("external_id", flat=True))
    result, failures = Result(), []
    last_batch = 0.0  # 마지막으로 사진을 받은 때 (monotonic)
    stop = should_stop or (lambda: False)
    # 반이 바뀌면 키즈노트 등록(enrollment)이 새로 생긴다: 지금 반과 예전 반 모두에서 읽는다 (같은 글은 한 번만)
    passes = [(client.reports if kind == "report" else client.albums)(
        Child(id=int(source.child_id or 0), name=source.name, enrollment=enr))
        for enr in enrollments for kind in ("report", "album")]
    for entries in passes:
        same_streak = older_streak = 0
        for e in entries:
            if stop():
                result.stopped = True
                break
            if end and e.date > end:
                continue
            if start and e.date < start:
                older_streak += 1
                if older_streak >= OLDER_STOP:  # 최신순이라 기간보다 예전 글이 이어지면 끝 (순서가 조금 섞여도 되게)
                    break
                continue
            older_streak = 0
            old = known.get((e.kind, e.id))
            missing = [m for m in e.images if media_key(m.url, m.id) not in have]
            if progress:
                progress(result, e.date)
            if old and old[1] == e.modified and not missing:
                same_streak += 1
                if not full and same_streak >= STOP_AFTER:
                    break
                continue
            same_streak = 0
            note = _save_note(source, e, old[0] if old else None)
            known[(e.kind, e.id)] = (note.id, e.modified)
            result.notes += 1
            if missing:
                if last_batch and _rest(settings.KIDSNOTE_ENTRY_PAUSE_SECONDS - (clock.monotonic() - last_batch), stop):
                    result.stopped = True
                    break
                last_batch = clock.monotonic()
            for m in missing:
                key = media_key(m.url, m.id)
                try:
                    _save_photo(source, note, e, client.download(m.url), m.filename, key)
                    have.add(key)
                    result.added += 1
                except (KidsnoteError, images.BadImage) as err:
                    log.warning("키즈노트 사진 %s 실패: %s", key, err)
                    failures.append(str(err) if isinstance(err, KidsnoteError) else "사진 파일을 읽지 못했어요.")
            if missing and after_entry:
                after_entry()
            if progress:
                progress(result, e.date)
        if result.stopped:
            break
    if failures:
        reason, _ = Counter(failures).most_common(1)[0]
        result.warning = f"키즈노트 사진 {len(failures)}장을 받지 못했어요 ({reason}). 다음 확인 때 다시 받아요."[:300]
    return result


def _enrollments(client, source: Source) -> list[int | None]:
    """이 아이의 키즈노트 등록들 (지금 반 먼저). 반이 바뀌었으면 사진 모음의 것도 새로 적어 둔다.
    아이를 못 찾으면(졸업 등) 적어 둔 것으로"""
    me = next((c for c in client.children() if c.id == int(source.child_id or 0)), None)
    if me is None:
        return [source.enrollment_id]
    if me.enrollment and me.enrollment != source.enrollment_id:
        log.info("키즈노트 %s 반이 바뀜: %s → %s", source.name, source.enrollment_id, me.enrollment)
        Source.objects.filter(id=source.id).update(enrollment_id=me.enrollment)
    ids = list(dict.fromkeys([me.enrollment, *me.enrollments, source.enrollment_id]))
    return [i for i in ids if i] or [None]


def _rest(seconds: float, stop) -> bool:
    """알림장 사이 쉬기. 그사이 중단하면 True"""
    until = clock.monotonic() + max(0.0, seconds)
    while (left := until - clock.monotonic()) > 0:
        if stop():
            return True
        clock.sleep(min(left, 3.0))
    return False


def _save_note(source: Source, e: Entry, note_id: int | None) -> Note:
    values = {"date": e.date, "title": e.title, "content": e.content, "author": e.author, "modified": e.modified,
              "raw": json.dumps(e.raw, ensure_ascii=False, default=str)[:200_000]}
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
