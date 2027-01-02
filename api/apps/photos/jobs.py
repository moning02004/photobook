"""오래 걸리는 일을 요청과 떼어 뒤에서 돌린다: 사진 가져오기, 포토북 고르기, 내보내기.

워커 프로세스마다 작은 스레드 풀 하나 (가족 규모라 큐 서버를 따로 두지 않는다).
포토북·내보내기는 맡은 프로세스가 HEARTBEAT 마다 heartbeat_at 을 남긴다 (기다리는 중인 것 포함).
프로세스가 내려가 그 표시가 DEAD_AFTER 넘게 끊기면 fail_stale 이 '끊겼어요'로 바꾸고, 다시 할 수 있다.
API 를 여러 개 띄워도 서로 하던 일을 잘못 끊지 않는다.
"""
import logging
import tempfile
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from apps import ai
from apps.files import images, storage
from apps.photos import curate, sync
from apps.photos.models import Book, BookItem, Export, Photo, Source
from apps.synology.client import SynologyError
from apps.synology.models import nas_of

log = logging.getLogger(__name__)


class CurateError(Exception):
    """사용자에게 그대로 보여 줄 한 줄 이유"""

STALE_AFTER = timedelta(minutes=45)   # 표시가 없던 옛 일
HEARTBEAT = 30                        # 초
DEAD_AFTER = timedelta(minutes=2)
CUT_OFF = "서버가 다시 시작돼 끊겼어요. 다시 해 주세요."
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="job")
_owned: dict[type, set[int]] = {}
_owned_lock = threading.Lock()
_beater: threading.Thread | None = None


def submit(fn, *args) -> None:
    """트랜잭션이 끝난 뒤에 돌린다 (방금 만든 행을 일꾼이 못 찾는 일이 없게)"""
    model = _TRACKED.get(fn)
    if model is None:
        transaction.on_commit(lambda: _pool.submit(fn, *args))
        return

    def start():
        _own(model, args[0])
        _pool.submit(_tracked, fn, model, *args)
    transaction.on_commit(start)


def later(seconds: float, fn, *args) -> None:
    """몇 초 뒤에 일꾼에게 (프로세스가 내려가면 사라진다 — 꼭 해야 하는 일은 tick 이 다시 본다)"""
    t = threading.Timer(seconds, lambda: _pool.submit(fn, *args))
    t.daemon = True
    t.start()


def _tracked(fn, model, obj_id, *rest):
    try:
        fn(obj_id, *rest)
    finally:
        with _owned_lock:
            _owned.get(model, set()).discard(obj_id)


def _own(model, obj_id: int) -> None:
    global _beater
    with _owned_lock:
        _owned.setdefault(model, set()).add(obj_id)
        if _beater is None or not _beater.is_alive():
            _beater = threading.Thread(target=_beat_forever, name="job-heartbeat", daemon=True)
            _beater.start()
    model.objects.filter(id=obj_id).update(heartbeat_at=timezone.now())


def beat() -> None:
    """이 프로세스가 맡은 일(기다리는 것 포함)에 '아직 하고 있어요' 표시"""
    with _owned_lock:
        owned = {m: list(ids) for m, ids in _owned.items() if ids}
    now = timezone.now()
    for model, ids in owned.items():
        model.objects.filter(id__in=ids).update(heartbeat_at=now)


def _beat_forever() -> None:
    while True:
        time.sleep(HEARTBEAT)
        try:
            close_old_connections()
            beat()
        except Exception:
            log.exception("작업 표시 남기기 실패")


def sync_source(source_id: int) -> None:
    sync.sync(source_id)


# ---- 포토북 고르기 -------------------------------------------------------------

def run_book(book_id: int) -> None:
    close_old_connections()
    book = Book.objects.filter(id=book_id).first()
    if not book:
        return

    def progress(text: str):
        Book.objects.filter(id=book_id).update(progress=text[:80])

    try:
        Book.objects.filter(id=book_id).update(status=Book.RUNNING, progress="부탁 읽는 중", error="", started_at=timezone.now())
        source_ids = list(book.sources.values_list("id", flat=True))
        if not book.criteria.get("title"):  # 아직 안 읽은 부탁 (화면에서 고른 기간만 들어 있을 수 있다)
            period, notes = book.criteria.get("period"), book.criteria.get("notes")
            book.criteria = curate.parse_prompt(book.prompt, period=period)
            if period:
                book.criteria["period"] = period
            if notes:  # 알림장으로 볼 포토북: '2026년 5월 베스트' → '2026년 5월 알림장'
                book.criteria["notes"] = notes
                if book.criteria.get("title", "").endswith("베스트"):
                    book.criteria["title"] = book.criteria["title"].removesuffix("베스트") + "알림장"
            Book.objects.filter(id=book_id).update(criteria=book.criteria, title=book.criteria["title"])
        progress("새 사진 확인 중")
        # 키즈노트는 전용 일꾼이 천천히 가져오므로 기다리지 않고 지금까지 가져온 것으로
        for sid in Source.objects.filter(group_id=book.group_id, **({"id__in": source_ids} if source_ids else {})) \
                .exclude(kind__in=[Source.UPLOAD, Source.KIDSNOTE]).values_list("id", flat=True):
            sync.sync(sid)
        limit = curate.pool_size(int(book.criteria.get("count") or curate.DEFAULT_COUNT)) if ai.enabled() else None
        pool = curate.candidates(book.group_id, book.criteria, source_ids, limit)
        if not pool:
            raise CurateError(curate.empty_reason(book.group_id, book.criteria, source_ids))
        if ai.enabled():
            curate.score(pool, progress)
        progress("고르는 중")
        chosen, summary = curate.pick(pool, book.criteria)
        chosen.sort(key=lambda pr: pr[0].taken_at)
        cover_id = max(chosen, key=lambda pr: pr[0].ai_score or 0)[0].id if chosen else None
        with transaction.atomic():
            BookItem.objects.filter(book_id=book_id).delete()
            BookItem.objects.bulk_create([BookItem(book_id=book_id, photo=p, position=i, reason=reason or "",
                                                   is_cover=p.id == cover_id) for i, (p, reason) in enumerate(chosen)])
            Book.objects.filter(id=book_id).update(status=Book.DONE, progress="", summary=summary,
                                                   model=ai.model_name(), finished_at=timezone.now())
        _notify_book(book)
    except CurateError as e:
        Book.objects.filter(id=book_id).update(status=Book.FAILED, error=str(e)[:300], progress="")
    except (ai.AIError, SynologyError) as e:
        Book.objects.filter(id=book_id).update(status=Book.FAILED, error=str(e)[:300], progress="")
    except Exception:
        log.exception("포토북 %s 실패", book_id)
        Book.objects.filter(id=book_id).update(status=Book.FAILED, error="사진을 고르지 못했어요. 다시 해 주세요.", progress="")


def _notify_book(book: Book) -> None:
    from apps.sso import together
    if book.created_by_id:
        together.notify(book.created_by_id, "포토북이 완성됐어요", f"'{book.title}' 사진을 골랐어요. 확인해 보세요.", f"books/{book.id}")


_stale_checked = 0.0


def fail_stale(force: bool = False) -> None:
    """프로세스가 내려가 멈춘 일 정리 (요청 때마다 가볍게 부른다)"""
    global _stale_checked
    if not force and time.monotonic() - _stale_checked < HEARTBEAT:
        return  # 화면이 자주 불러도 DB 는 30초에 한 번만 훑는다
    _stale_checked = time.monotonic()
    now = timezone.now()
    dead, cutoff = now - DEAD_AFTER, now - STALE_AFTER
    working = [Book.PENDING, Book.RUNNING]
    # 맡은 서버의 표시가 끊김 → 서버가 내려갔다
    Book.objects.filter(status__in=working, heartbeat_at__lt=dead).update(status=Book.FAILED, error=CUT_OFF, progress="")
    Export.objects.filter(status__in=working, heartbeat_at__lt=dead).update(status=Book.FAILED, error=CUT_OFF, progress="")
    # 표시가 한 번도 없던 것 (이 기능 전에 시작한 일)
    Book.objects.filter(status__in=working, heartbeat_at__isnull=True).filter(
        Q(started_at__lt=cutoff) | Q(started_at__isnull=True, created_at__lt=cutoff)).update(
        status=Book.FAILED, error="너무 오래 걸려 멈췄어요. 다시 해 주세요.", progress="")
    Export.objects.filter(status__in=working, heartbeat_at__isnull=True, created_at__lt=cutoff).update(
        status=Book.FAILED, error="너무 오래 걸려 멈췄어요. 다시 해 주세요.", progress="")


# ---- 내보내기 -------------------------------------------------------------------

def _book_photos(book: Book) -> list[Photo]:
    items = BookItem.objects.filter(book=book).select_related("photo", "photo__source").order_by("position", "id")
    return [it.photo for it in items]


def photo_bytes(photo: Photo, client_cache: dict) -> tuple[bytes, str]:
    """내보낼 사진 한 장: 보정본 > 직접 올린 원본 > NAS 원본 > 화면용 (이름, 바이트)"""
    stem = Path(photo.filename).stem or f"photo_{photo.id}"
    if photo.edited_key:
        return storage.get_bytes(photo.edited_key), f"{stem}_edit.jpg"
    if photo.original_key:
        return storage.get_bytes(photo.original_key), photo.filename
    if photo.external_id:
        try:
            client = client_cache.get(photo.source_id) or client_cache.setdefault(photo.source_id, sync.client_for(photo.source))
            r = client.download(photo.external_id)
            try:
                return r.content, photo.filename
            finally:
                r.close()
        except SynologyError as e:
            log.warning("원본 %s 받기 실패, 화면용으로: %s", photo.id, e)
    return storage.get_bytes(photo.key), f"{stem}.webp"


def _unique(name: str, used: set[str], index: int) -> str:
    name = f"{index:03d}_{name}"
    while name in used:
        name = f"{uuid.uuid4().hex[:4]}_{name}"
    used.add(name)
    return name


def _write_zip(book: Book, photos: list[Photo], progress) -> Path:
    tmp = Path(tempfile.mkstemp(suffix=".zip")[1])
    cache: dict = {}
    used: set[str] = set()
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as zf:  # 사진은 이미 압축돼 있다
        for i, p in enumerate(photos, 1):
            progress(f"사진 모으는 중 {i}/{len(photos)}")
            data, name = photo_bytes(p, cache)
            zf.writestr(_unique(name, used, i), data)
    return tmp


def safe_name(text: str) -> str:
    return "".join(c for c in text if c not in '\\/:*?"<>|').strip()[:60] or "photobook"


def run_export(export_id: int) -> None:
    close_old_connections()
    ex = Export.objects.select_related("book").filter(id=export_id).first()
    if not ex:
        return
    book = ex.book

    def progress(text: str):
        Export.objects.filter(id=export_id).update(progress=text[:80])

    tmp: Path | None = None
    try:
        Export.objects.filter(id=export_id).update(status=Book.RUNNING)
        photos = _book_photos(book)
        if not photos:
            raise CurateError("포토북에 사진이 없어요.")
        result: dict = {}
        if ex.kind == Export.ZIP:
            tmp = _write_zip(book, photos, progress)
            key = f"exports/{uuid.uuid4().hex}.zip"
            storage.put_file(key, tmp, "application/zip")
            ex.result_key = key
            result = {"filename": f"{safe_name(book.title)}.zip", "count": len(photos)}
        else:
            nas = nas_of(book.group_id)
            if nas is None:
                raise CurateError("NAS 연결이 없어요. 설정에서 NAS 를 먼저 연결해 주세요.")
            client = nas.client()
            if ex.kind == Export.ALBUM:
                result = _to_album(client, nas, book, photos, progress)
            elif ex.kind == Export.FOLDER:
                folder = client.create_folder(nas.upload_folder, safe_name(book.title))
                cache: dict = {}
                used: set[str] = set()
                for i, p in enumerate(photos, 1):
                    progress(f"NAS 에 올리는 중 {i}/{len(photos)}")
                    data, name = photo_bytes(p, cache)
                    client.upload(folder, _unique(name, used, i), data)
                Book.objects.filter(id=book.id).update(nas_folder=folder, exported_at=timezone.now())
                result = {"folder": folder, "count": len(photos)}
            elif ex.kind == Export.NAS_ZIP:
                tmp = _write_zip(book, photos, progress)
                progress("NAS 에 zip 올리는 중")
                with tmp.open("rb") as f:
                    client.upload(nas.upload_folder, f"{safe_name(book.title)}.zip", f, "application/zip")
                result = {"folder": nas.upload_folder, "filename": f"{safe_name(book.title)}.zip"}
        Export.objects.filter(id=export_id).update(status=Book.DONE, progress="", result=result,
                                                   result_key=ex.result_key, finished_at=timezone.now())
    except (CurateError, SynologyError) as e:
        Export.objects.filter(id=export_id).update(status=Book.FAILED, error=str(e)[:300], progress="")
    except Exception:
        log.exception("내보내기 %s 실패", export_id)
        Export.objects.filter(id=export_id).update(status=Book.FAILED, error="내보내지 못했어요. 다시 해 주세요.", progress="")
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def nas_item(p: Photo) -> int | None:
    """이 사진의 내 NAS 사진 번호 (없으면 None)"""
    if p.source.kind in (Source.ALBUM, Source.LIBRARY):
        return p.external_id
    if p.source.kind == Source.KIDSNOTE:
        return p.nas_item_id
    return None


def _to_album(client, nas, book: Book, photos: list[Photo], progress) -> dict:
    """NAS 에 있는 사진은 그대로 앨범에 묶는다. 보정본·직접 올린 사진은 업로드 폴더에 올려 두고 알린다
    (Synology Photos 가 새 파일을 색인한 뒤에야 앨범에 넣을 수 있어서)"""
    # 공유 링크 사진은 남의 공간일 수 있어 번호로 묶지 않고 올린다. 키즈노트 사진은 NAS 에 올라간 번호로
    in_place = [p for p in photos if not p.edited_key and nas_item(p)]
    on_nas = [nas_item(p) for p in in_place]
    others = [p for p in photos if p not in in_place]
    result: dict = {"in_album": len(on_nas), "uploaded": 0}
    if on_nas:
        progress("NAS 앨범 만드는 중")
        album_id = client.create_album(book.title, on_nas)
        Book.objects.filter(id=book.id).update(nas_album_id=album_id, exported_at=timezone.now())
        result["album_id"] = album_id
    if others:
        folder = client.create_folder(nas.upload_folder, safe_name(book.title))
        cache: dict = {}
        used: set[str] = set()
        for i, p in enumerate(others, 1):
            progress(f"NAS 에 올리는 중 {i}/{len(others)}")
            data, name = photo_bytes(p, cache)
            client.upload(folder, _unique(name, used, i), data)
        Book.objects.filter(id=book.id).update(nas_folder=folder, exported_at=timezone.now())
        result.update(uploaded=len(others), folder=folder)
    return result


def cleanup_exports() -> int:
    """하루 지난 zip 은 지운다"""
    old = list(Export.objects.filter(kind=Export.ZIP, created_at__lt=timezone.now() - timedelta(days=1))
               .exclude(result_key="").values_list("id", "result_key"))
    for _, key in old:
        storage.delete(key)
    Export.objects.filter(id__in=[i for i, _ in old]).update(result_key="")
    return len(old)


# ---- 매주 베스트 ----------------------------------------------------------------

def weekly_best(now: datetime | None = None) -> list[int]:
    """weekly_best 를 켠 출처마다 지난주(월~일) 베스트를 만든다. 이미 만든 주는 건너뛴다"""
    from zoneinfo import ZoneInfo
    today = (now or timezone.now()).astimezone(ZoneInfo("Asia/Seoul")).date()
    start = today - timedelta(days=today.weekday() + 7)
    end = start + timedelta(days=6)
    made = []
    for src in Source.objects.filter(weekly_best=True).select_related("group"):
        title = f"{start.month}월 {start.day}일 주간 베스트"
        if Book.objects.filter(group_id=src.group_id, auto=True, criteria__start=start.isoformat(), sources=src).exists():
            continue
        book = Book.objects.create(group_id=src.group_id, title=title, prompt=f"{start}~{end} 베스트 12장", auto=True,
                                   created_by=src.created_by,
                                   criteria={"start": start.isoformat(), "end": end.isoformat(), "count": 12,
                                             "theme": "", "title": title})
        book.sources.add(src)
        run_book(book.id)
        made.append(book.id)
    return made


def process_upload(group_id: int, source: Source, user_id: int, data: bytes, filename: str) -> Photo:
    """직접 올린 사진: 원본은 버킷에, 화면용·작은 것도 만든다"""
    p = images.process(data)
    base = f"photos/{uuid.uuid4().hex}"
    ext = Path(filename).suffix.lower()[:6] or ".jpg"
    storage.put_bytes(f"{base}_o{ext}", data, storage.content_type_of(ext))
    storage.put_bytes(f"{base}.webp", p.full, "image/webp")
    storage.put_bytes(f"{base}_t.webp", p.thumb, "image/webp")
    return Photo.objects.create(group_id=group_id, source=source, filename=Path(filename).name[:255] or "photo.jpg",
                                taken_at=p.taken_at or timezone.now(), width=p.width, height=p.height,
                                filesize=len(data), key=f"{base}.webp", thumb_key=f"{base}_t.webp",
                                original_key=f"{base}_o{ext}", sharpness=p.sharpness, dhash=p.dhash, uploaded_by_id=user_id)


# 맡은 동안 heartbeat_at 을 남기는 일
_TRACKED = {run_book: Book, run_export: Export}
