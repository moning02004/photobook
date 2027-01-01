"""출처(NAS 앨범·공유 링크·개인 공간)에서 새 사진을 가져온다.

1. 공유 링크·NAS 앨범은 매번 전부 훑는다 (몇백~몇천 장, 500장씩 한 번에). 개인 공간 전체는 찍은 시각 최신순으로
   읽다가 이미 아는 가장 최근 사진보다 하루 넘게 오래된 것이 나오면 멈춘다.
2. 모르는 사진만 한 번에 만들고(bulk_create), NAS 썸네일(xl)을 받아 화면용 webp 와 선명도·dHash 를 만든다.
3. 개인 공간 전체는 처음에 최근 INITIAL_DAYS(400일)까지만.
4. 미리보기를 못 받은 사진(key 없음)은 다음 가져오기 때 다시 받는다. 받지 못한 사진이 있으면 이유를 sync_error 에 남긴다.
"""
import logging
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from apps.files import images, storage
from apps.photos.models import Photo, Source
from apps.synology.client import Client, SynologyError, parse_share_link
from apps.synology.models import NasConnection, nas_of

log = logging.getLogger(__name__)
INITIAL_DAYS = 400
THUMB_WORKERS = 4


def client_for(source: Source) -> Client:
    if source.kind in (Source.KIDSNOTE, Source.UPLOAD):
        raise SynologyError("이 사진은 NAS 에서 받지 않아요.")
    if source.kind == Source.SHARE:
        base, passphrase = parse_share_link(source.link)
        nas = nas_of(source.group_id)
        return Client(base, passphrase=passphrase, verify=nas.verify_ssl if nas else None)
    nas = nas_of(source.group_id)
    if nas is None:
        raise SynologyError("NAS 연결이 없어요. 설정에서 NAS 를 먼저 연결해 주세요.")
    return nas.client()


RETRY_THUMBS = 500  # 한 번에 다시 받아 볼 미리보기 수


def _store_thumb(client: Client, photo_id: int, item_id: int, cache_key: str) -> dict | str:
    """성공하면 고칠 값, 실패하면 이유"""
    try:
        data = client.thumbnail(item_id, cache_key, "xl")
        p = images.process(data)
    except SynologyError as e:
        log.warning("썸네일 %s 실패: %s", item_id, e)
        return str(e)
    except images.BadImage as e:
        log.warning("썸네일 %s 실패: %s", item_id, e)
        return "NAS 가 준 미리보기를 읽지 못했어요."
    base = f"photos/{uuid.uuid4().hex}"
    storage.put_bytes(f"{base}.webp", p.full, "image/webp")
    storage.put_bytes(f"{base}_t.webp", p.thumb, "image/webp")
    return {"id": photo_id, "key": f"{base}.webp", "thumb_key": f"{base}_t.webp", "sharpness": p.sharpness, "dhash": p.dhash}


def sync(source_id: int) -> int:
    """새로 들어온 사진 수. 실패하면 source.sync_error 에 남긴다"""
    close_old_connections()
    # 맡기: 돌고 있지 않거나, 돌던 것이 15분 넘게 멈춰 있으면 (다른 일꾼과 겹치지 않게 한 줄 UPDATE 로)
    claimed = Source.objects.filter(id=source_id).exclude(kind=Source.UPLOAD).filter(
        ~Q(sync_status="running") | Q(sync_started_at__lt=timezone.now() - timedelta(minutes=15))
    ).update(sync_status="running", sync_started_at=timezone.now())
    if not claimed:
        return 0
    source = Source.objects.get(id=source_id)
    if source.kind == Source.KIDSNOTE:
        return _sync_kidsnote(source)
    try:
        client = client_for(source)
        if source.kind != Source.LIBRARY:
            # 공유 링크·앨범은 정해진 사진 묶음: 매번 전부 훑어 빠진 사진을 채운다 (예전 사진을 나중에 넣어도 들어온다)
            since = None
        elif source.newest_taken_at:
            since = source.newest_taken_at - timedelta(days=1)
        else:
            since = timezone.now() - timedelta(days=INITIAL_DAYS)
        album_id = source.album_id if source.kind == Source.ALBUM else None
        listed = list(client.iter_items(album_id=album_id, since=since))
        fresh = [it for it in listed if it.type != "video"]
        counts = {"remote_count": len(fresh), "video_count": len(listed) - len(fresh)} if since is None else {}
        known = set(Photo.objects.filter(source=source, external_id__in=[it.id for it in fresh])
                    .values_list("external_id", flat=True))
        new_items = [it for it in fresh if it.id not in known]
        now = timezone.now()
        with transaction.atomic():
            Photo.objects.bulk_create([
                Photo(group_id=source.group_id, source=source, external_id=it.id, cache_key=it.cache_key,
                      filename=it.filename, taken_at=it.taken_at or now, width=it.width, height=it.height,
                      filesize=it.filesize, tags=it.tags, people=it.people)
                for it in new_items], batch_size=500)
        # 미리보기가 없는 사진: 방금 만든 것 + 전에 실패한 것 (bulk_create 가 id 를 안 주는 DB 도 있어 다시 읽는다)
        rows = list(Photo.objects.filter(source=source, key="").order_by("-taken_at")
                    .values_list("id", "external_id", "cache_key")[:RETRY_THUMBS + len(new_items)])
        with ThreadPoolExecutor(max_workers=THUMB_WORKERS) as pool:
            results = list(pool.map(lambda r: _store_thumb(client, *r), rows))
        done = [r for r in results if isinstance(r, dict)]
        failed = [r for r in results if isinstance(r, str)]
        Photo.objects.bulk_update([Photo(**d) for d in done], ["key", "thumb_key", "sharpness", "dhash"], batch_size=200)
        error = ""
        if failed:
            reason, n = Counter(failed).most_common(1)[0]
            log.warning("모음 %s: 미리보기 %d장 실패 %s", source.id, len(failed), Counter(failed).most_common(3))
            error = (f"사진 {len(failed)}장의 미리보기를 받지 못했어요 ({reason}"
                     f"{f' 외 {len(failed) - n}장은 다른 이유' if n < len(failed) else ''}). 다음 확인 때 다시 받아요.")[:300]
        newest = max((it.taken_at for it in fresh if it.taken_at), default=source.newest_taken_at)
        Source.objects.filter(id=source.id).update(sync_status="failed" if failed and not done else "idle",
                                                   sync_error=error, synced_at=now, newest_taken_at=newest, **counts)
        if source.kind != Source.SHARE:
            NasConnection.objects.filter(group_id=source.group_id).update(last_ok_at=now, last_error="")
        if done:
            _notify_new(source, len(done))
        return len(done)
    except (SynologyError, storage.StorageError) as e:
        Source.objects.filter(id=source_id).update(sync_status="failed", sync_error=str(e)[:300], synced_at=timezone.now())
        return 0
    except Exception:
        log.exception("사진 가져오기 %s 실패", source_id)
        Source.objects.filter(id=source_id).update(sync_status="failed", sync_error="사진을 가져오지 못했어요.",
                                                   synced_at=timezone.now())
        return 0


def _sync_kidsnote(source: Source) -> int:
    from apps.kidsnote import nas as kidsnote_nas
    from apps.kidsnote import sync as kidsnote_sync
    from apps.kidsnote.client import KidsnoteError
    from apps.kidsnote.models import KidsnoteAccount
    now = timezone.now()
    nas_warning = [""]

    def to_nas():  # 알림장 하나를 받을 때마다 바로 NAS 에 (앨범에 넣기는 10초 뒤)
        account = KidsnoteAccount.objects.filter(group_id=source.group_id).first()
        if not account:
            return
        try:
            nas_warning[0] = kidsnote_nas.save(account, source) or nas_warning[0]
        except Exception:  # NAS 는 곁일: 실패해도 가져오기는 계속
            log.exception("키즈노트 → NAS 실패")
            nas_warning[0] = "NAS 에 다 올리지 못했어요. 다음에 이어서 올려요."

    def beat(result, day):  # 맡고 있다는 표시 (오래 걸려도 다른 일꾼이 같은 아이를 또 가져오지 않게)
        Source.objects.filter(id=source.id).update(sync_started_at=timezone.now())
    try:
        # 자동 확인: 늘 최근 AUTO_DAYS 일만 (새 글은 6시간마다 보니 넉넉하다). 더 예전 것은 관리자가 '수집'으로
        start = timezone.localdate() - timedelta(days=kidsnote_sync.AUTO_DAYS)
        result = kidsnote_sync.run(source, start=start, after_entry=to_nas, progress=beat)
        added = result.added
        KidsnoteAccount.objects.filter(group_id=source.group_id).update(last_ok_at=now, last_error="")
        to_nas()  # 남은 것 (예: 전에 실패한 것)
        warning = result.warning or nas_warning[0]
    except KidsnoteError as e:
        KidsnoteAccount.objects.filter(group_id=source.group_id).update(last_error=str(e)[:300])
        Source.objects.filter(id=source.id).update(sync_status="failed", sync_error=str(e)[:300], synced_at=now)
        return 0
    except Exception:
        log.exception("키즈노트 가져오기 %s 실패", source.id)
        Source.objects.filter(id=source.id).update(sync_status="failed", sync_error="키즈노트를 가져오지 못했어요.",
                                                   synced_at=now)
        return 0
    newest = Photo.objects.filter(source=source).order_by("-taken_at").values_list("taken_at", flat=True).first()
    Source.objects.filter(id=source.id).update(sync_status="idle", sync_error=warning, synced_at=now, newest_taken_at=newest)
    if added:
        _notify_new(source, added)
    return added


def _notify_new(source: Source, count: int) -> None:
    from apps.groups.models import Membership
    from apps.sso import together
    if not together.enabled():
        return
    for user_id in Membership.objects.filter(group_id=source.group_id).values_list("user_id", flat=True):
        together.notify(user_id, "새 사진이 올라왔어요", f"'{source.name}'에 사진 {count}장이 새로 들어왔어요. 확인해 보세요.", "home")


def due_sources():
    """확인할 때가 된 출처 (SYNC_INTERVAL_MINUTES 마다)"""
    now = timezone.now()
    cutoff = now - timedelta(minutes=settings.SYNC_INTERVAL_MINUTES or 60)
    # 키즈노트는 tick 에서 하지 않는다 — 알림장 사이를 쉬어 오래 걸려서 전용 일꾼(apps.kidsnote.worker)이 맡는다
    return Source.objects.exclude(kind__in=[Source.UPLOAD, Source.KIDSNOTE]).filter(
        Q(synced_at__isnull=True) | Q(synced_at__lt=cutoff))
