import secrets
from datetime import date, datetime

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponseRedirect, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps import ai
from apps.files import images, storage
from apps.groups.access import membership, owner
from apps.groups.models import Group, Membership
from apps.photos import crypto, jobs, sync
from apps.photos.models import Book, BookItem, Export, Note, Photo, Source
from apps.photos.serializers import book_json, export_json, note_json, photo_json, source_json
from apps.synology.client import SynologyError, parse_share_link
from apps.synology.models import NasConnection, nas_of

PAGE = 60


def _own_photo(user, photo_id) -> Photo:
    p = Photo.objects.select_related("source").filter(id=photo_id, group__memberships__user=user).first()
    if p is None:
        raise Http404
    return p


def _own_book(user, book_id) -> Book:
    b = Book.objects.select_related("created_by").filter(id=book_id, group__memberships__user=user).first()
    if b is None:
        raise Http404
    return b


def _sync_due(group_id: int) -> None:
    """확인할 때가 된 출처는 뒤에서 새 사진을 가져온다 (화면은 기다리지 않는다)"""
    for sid in sync.due_sources().filter(group_id=group_id).exclude(sync_status="running").values_list("id", flat=True):
        jobs.submit(jobs.sync_source, sid)


def _covers(books: list[Book]) -> dict[int, Photo]:
    items = BookItem.objects.filter(book__in=books, is_cover=True).select_related("photo")
    return {it.book_id: it.photo for it in items}


# ---- 홈 -----------------------------------------------------------------------

class HomeView(APIView):
    """새 사진(내가 마지막으로 본 뒤 들어온 것) · 최근 포토북 · 출처 상태"""

    def get(self, request, group_id):
        m = membership(request.user, group_id)
        jobs.fail_stale()
        with transaction.atomic():
            _sync_due(group_id)
        photos = Photo.objects.filter(group_id=group_id).exclude(key="")
        new_qs = photos.filter(added_at__gt=m.photos_seen_at) if m.photos_seen_at else photos
        new_count = new_qs.count()
        new_photos = list(new_qs.select_related(None).order_by("-taken_at")[:12])
        books = list(Book.objects.filter(group_id=group_id).select_related("created_by")
                     .annotate(n=Count("items")).order_by("-created_at")[:6])
        covers = _covers(books)
        sources = list(Source.objects.filter(group_id=group_id).annotate(n=Count("photos")).order_by("id"))
        nas = nas_of(group_id)
        return Response({
            "group": {"id": m.group.id, "name": m.group.name},
            "ai_enabled": ai.enabled(), "ai_model": ai.model_name(), "nas_connected": nas is not None,
            "new_count": new_count, "new_photos": [photo_json(p) for p in new_photos],
            "total_photos": photos.count(),
            "books": [book_json(b, covers.get(b.id), b.n) for b in books],
            "sources": [source_json(s, s.n) for s in sources],
            "syncing": any(s.sync_status == "running" for s in sources),
        })


class SeenView(APIView):
    def post(self, request, group_id):
        m = membership(request.user, group_id)
        Membership.objects.filter(id=m.id).update(photos_seen_at=timezone.now())
        return Response(status=204)


# ---- NAS 연결 ------------------------------------------------------------------

def nas_json(nas) -> dict | None:
    if nas is None:
        return None
    return {"base_url": nas.base_url, "account": nas.account, "verify_ssl": nas.verify_ssl,
            "upload_folder": nas.upload_folder, "last_ok_at": nas.last_ok_at.isoformat() if nas.last_ok_at else None,
            "last_error": nas.last_error}


class NasView(APIView):
    """그룹의 NAS 연결 (관리자만 바꾼다). 비밀번호는 돌려주지 않는다."""
    throttle_scope = "login"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method in ("PUT", "POST") else super().get_throttles()

    def get(self, request, group_id):
        m = membership(request.user, group_id)
        return Response({"nas": nas_json(NasConnection.objects.filter(group=m.group).first())})

    def put(self, request, group_id):
        m = owner(request.user, group_id)
        from apps.synology.client import Client, normalize_base_url
        nas = NasConnection.objects.filter(group=m.group).first()
        d = request.data
        try:
            base = normalize_base_url(str(d.get("base_url", "")))
        except SynologyError as e:
            return Response({"base_url": [str(e)]}, status=400)
        account = str(d.get("account", "")).strip()[:150]
        password = str(d.get("password", "")) or (nas.password if nas and nas.account == account else "")
        if not account or not password:
            return Response({"account": ["NAS 아이디와 비밀번호를 넣어 주세요."]}, status=400)
        verify = bool(d.get("verify_ssl", True))
        folder = str(d.get("upload_folder") or "/home/Photos/Photobook").strip()[:300]
        if not folder.startswith("/"):
            return Response({"upload_folder": ["올릴 폴더는 /home/Photos/Photobook 처럼 / 로 시작해요."]}, status=400)
        client = Client(base, account, password, verify=verify)
        try:
            client.check()
        except SynologyError as e:
            return Response({"detail": str(e)}, status=400)
        nas = nas or NasConnection(group=m.group)
        nas.base_url, nas.account, nas.password, nas.verify_ssl = base, account, password, verify
        nas.session, nas.upload_folder, nas.last_ok_at, nas.last_error = client.sid, folder, timezone.now(), ""
        nas.save()
        return Response({"nas": nas_json(nas)})

    def delete(self, request, group_id):
        m = owner(request.user, group_id)
        nas = NasConnection.objects.filter(group=m.group).first()
        if nas:
            nas.client().logout()
            nas.delete()
        return Response(status=204)


class NasAlbumsView(APIView):
    def get(self, request, group_id):
        membership(request.user, group_id)
        nas = nas_of(group_id)
        if nas is None:
            return Response({"detail": "NAS 연결이 없어요."}, status=400)
        try:
            return Response(nas.client().albums())
        except SynologyError as e:
            return Response({"detail": str(e)}, status=400)


# ---- 사진 모음 -----------------------------------------------------------------

class SourceListView(APIView):
    def get(self, request, group_id):
        membership(request.user, group_id)
        # 사진 화면에 보이는 것(미리보기 있는 사진)만 센다
        sources = Source.objects.filter(group_id=group_id).annotate(
            n=Count("photos", filter=~Q(photos__key=""))).order_by("id")
        return Response([source_json(s, s.n) for s in sources])

    def post(self, request, group_id):
        m = membership(request.user, group_id)
        d = request.data
        kind = str(d.get("kind", ""))
        name = str(d.get("name", "")).strip()[:80]
        src = Source(group=m.group, kind=kind, created_by=request.user)
        if kind == Source.SHARE:
            link = str(d.get("link", "")).strip()[:500]
            try:
                base, passphrase = parse_share_link(link)
            except SynologyError as e:
                return Response({"link": [str(e)]}, status=400)
            src.link, src.link_index = link, crypto.blind_index(f"{base}|{passphrase}")
            src.name = name or "공유 링크"
        elif kind == Source.ALBUM:
            if nas_of(group_id) is None:
                return Response({"detail": "NAS 를 먼저 연결해 주세요."}, status=400)
            try:
                src.album_id = int(d.get("album_id"))
            except (TypeError, ValueError):
                return Response({"album_id": ["앨범을 골라 주세요."]}, status=400)
            src.name = name or "NAS 앨범"
        elif kind == Source.LIBRARY:
            if nas_of(group_id) is None:
                return Response({"detail": "NAS 를 먼저 연결해 주세요."}, status=400)
            if Source.objects.filter(group=m.group, kind=Source.LIBRARY).exists():
                return Response({"detail": "개인 공간 전체는 이미 있어요."}, status=400)
            src.name = name or "NAS 사진 전체"
        else:
            return Response({"kind": ["모음 종류를 골라 주세요."]}, status=400)
        src.weekly_best = bool(d.get("weekly_best", False))
        try:
            with transaction.atomic():
                src.save()
                jobs.submit(jobs.sync_source, src.id)
        except IntegrityError:
            return Response({"link": ["이미 넣은 공유 링크예요."]}, status=400)
        return Response(source_json(src, 0), status=201)


class SourceDetailView(APIView):
    def _get(self, request, source_id) -> Source:
        s = Source.objects.filter(id=source_id, group__memberships__user=request.user).first()
        if s is None:
            raise Http404
        return s

    def patch(self, request, source_id):
        s = self._get(request, source_id)
        fields = []
        if "name" in request.data:
            s.name = str(request.data["name"]).strip()[:80] or s.name
            fields.append("name")
        if "weekly_best" in request.data:
            s.weekly_best = bool(request.data["weekly_best"])
            fields.append("weekly_best")
        s.save(update_fields=fields)
        return Response(source_json(s))

    def delete(self, request, source_id):
        s = self._get(request, source_id)
        owner(request.user, s.group_id)
        s.delete()  # 사진 행은 함께 지워지고 파일은 신호가 지운다
        return Response(status=204)


class SourceSyncView(APIView):
    def post(self, request, source_id):
        s = Source.objects.filter(id=source_id, group__memberships__user=request.user).first()
        if s is None:
            raise Http404
        if s.kind == Source.KIDSNOTE:  # 전용 일꾼이 1분 안에 (천천히 가져오므로 여기서 돌리지 않는다)
            Source.objects.filter(id=s.id).exclude(sync_status="running").update(synced_at=None)
            return Response(status=202)
        with transaction.atomic():
            jobs.submit(jobs.sync_source, s.id)
        return Response(status=202)


# ---- 사진 ---------------------------------------------------------------------

class PhotoListView(APIView):
    """사진 목록 (찍은 시각 최신순, before=<찍은 시각>_<번호> 로 다음 쪽). 여러 장 올리기."""
    throttle_scope = "photo"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request, group_id):
        m = membership(request.user, group_id)
        qs = Photo.objects.filter(group_id=group_id).exclude(key="")
        if (src := request.query_params.get("source")) and src.isdigit():
            qs = qs.filter(source_id=int(src))
        if request.query_params.get("new") == "1" and m.photos_seen_at:
            qs = qs.filter(added_at__gt=m.photos_seen_at)
        if (before := request.query_params.get("before")) and "_" in before:
            t, pid = before.rsplit("_", 1)
            try:
                at = datetime.fromisoformat(t)
                qs = qs.filter(Q(taken_at__lt=at) | Q(taken_at=at, id__lt=int(pid)))
            except ValueError:
                pass
        rows = list(qs.order_by("-taken_at", "-id")[:PAGE + 1])
        more = len(rows) > PAGE
        rows = rows[:PAGE]
        nxt = f"{rows[-1].taken_at.isoformat()}_{rows[-1].id}" if more else None
        return Response({"items": [photo_json(p) for p in rows], "next": nxt})

    def post(self, request, group_id):
        m = membership(request.user, group_id)
        files = request.FILES.getlist("files") or request.FILES.getlist("file")
        if not files:
            return Response({"detail": "사진을 골라 주세요."}, status=400)
        if len(files) > 100:
            return Response({"detail": "한 번에 100장까지 올릴 수 있어요."}, status=400)
        src, _ = Source.objects.get_or_create(group=m.group, kind=Source.UPLOAD,
                                              defaults={"name": "직접 올린 사진", "created_by": request.user})
        done, failed = [], []
        for f in files:
            try:
                done.append(jobs.process_upload(m.group_id, src, request.user.id, f.read(), f.name))
            except images.BadImage:
                failed.append(f.name)
        return Response({"items": [photo_json(p) for p in done], "failed": failed}, status=201)


class PhotoDetailView(APIView):
    def get(self, request, photo_id):
        p = _own_photo(request.user, photo_id)
        # 지우기는 직접 올린 사진만 (NAS 사진은 포토북에 쓴 사본만 있고 NAS 원본은 건드리지 않는다)
        return Response(photo_json(p) | {"edit": p.edit, "deletable": p.source.kind == Source.UPLOAD})

    def delete(self, request, photo_id):
        p = _own_photo(request.user, photo_id)
        if p.source.kind != Source.UPLOAD:
            return Response({"detail": "NAS 사진은 여기서 지우지 않아요. 포토북에서 빼 주세요."}, status=400)
        p.delete()
        return Response(status=204)


class PhotoOriginalView(APIView):
    """보정용 원본 (NAS 에서 받아 그대로 넘긴다). 원본을 못 받으면 화면용으로"""

    def get(self, request, photo_id):
        p = _own_photo(request.user, photo_id)
        if p.original_key:
            chunks, size, ctype = storage.open_stream(p.original_key)
            return _stream(chunks, ctype, size)
        if p.external_id:
            try:
                r = sync.client_for(p.source).download(p.external_id)
                return _stream(r.iter_content(256 * 1024), r.headers.get("Content-Type") or "image/jpeg",
                               r.headers.get("Content-Length"), r.close)
            except SynologyError:
                pass
        chunks, size, ctype = storage.open_stream(p.key)
        return _stream(chunks, ctype, size)


def _stream(chunks, ctype, size, close=None):
    resp = StreamingHttpResponse(chunks, content_type=ctype)
    if size:
        resp["Content-Length"] = str(size)
    resp["Cache-Control"] = "private, max-age=3600"
    if close:
        resp._resource_closers.append(close)
    return resp


class PhotoEditView(APIView):
    """보정한 사진 저장 (브라우저가 그린 JPEG + 보정 값) / 되돌리기"""
    throttle_scope = "photo"

    def get_throttles(self):
        return [ScopedRateThrottle()]

    def put(self, request, photo_id):
        p = _own_photo(request.user, photo_id)
        f = request.FILES.get("image")
        if not f:
            return Response({"detail": "보정한 사진이 없어요."}, status=400)
        try:
            data = images.to_jpeg(f.read())
            processed = images.process(data)
        except images.BadImage as e:
            return Response({"detail": str(e)}, status=400)
        import json
        import uuid
        try:
            edit = json.loads(request.data.get("edit") or "null")
        except ValueError:
            edit = None
        old = [p.edited_key]
        base = f"edits/{uuid.uuid4().hex}"
        storage.put_bytes(f"{base}.jpg", data, "image/jpeg")
        storage.put_bytes(f"{base}_t.webp", processed.thumb, "image/webp")
        old.append(p.thumb_key if p.edited_key else "")
        p.edited_key, p.edit, p.thumb_key = f"{base}.jpg", edit if isinstance(edit, dict) else None, f"{base}_t.webp"
        p.save(update_fields=["edited_key", "edit", "thumb_key"])
        for k in old:
            storage.delete(k)
        return Response(photo_json(p) | {"edit": p.edit})

    def delete(self, request, photo_id):
        p = _own_photo(request.user, photo_id)
        if p.edited_key:
            storage.delete(p.edited_key)
            storage.delete(p.thumb_key)
            # 원래 작은 사진은 화면용에서 다시 만든다
            thumb = images.process(storage.get_bytes(p.key)).thumb
            key = p.key.replace(".webp", "_t.webp")
            storage.put_bytes(key, thumb, "image/webp")
            p.edited_key, p.edit, p.thumb_key = "", None, key
            p.save(update_fields=["edited_key", "edit", "thumb_key"])
        return Response(photo_json(p) | {"edit": None})


# ---- 포토북 --------------------------------------------------------------------

class BookListView(APIView):
    throttle_scope = "curate"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request, group_id):
        membership(request.user, group_id)
        jobs.fail_stale()
        qs = Book.objects.filter(group_id=group_id).select_related("created_by").annotate(n=Count("items"))
        if request.query_params.get("mine") == "1":
            qs = qs.filter(created_by=request.user)
        books = list(qs.order_by("-created_at")[:200])
        covers = _covers(books)
        return Response([book_json(b, covers.get(b.id), b.n) for b in books])

    def post(self, request, group_id):
        m = membership(request.user, group_id)
        prompt = str(request.data.get("prompt", "")).strip()[:300]
        period = {}
        for k in ("start", "end"):
            v = str(request.data.get(k) or "").strip()
            if v:
                try:
                    period[k] = date.fromisoformat(v[:10]).isoformat()
                except ValueError:
                    return Response({k: ["날짜를 YYYY-MM-DD 로 주세요."]}, status=400)
        if period.get("start") and period.get("end") and period["end"] < period["start"]:
            return Response({"end": ["끝 날짜가 시작 날짜보다 앞이에요."]}, status=400)
        if not prompt and not period:
            return Response({"prompt": ["어떤 사진을 고를지 적거나 기간을 골라 주세요."]}, status=400)
        ids = [int(i) for i in request.data.get("source_ids") or [] if str(i).isdigit()]
        sources = list(Source.objects.filter(group=m.group, id__in=ids))
        if not Source.objects.filter(group=m.group).exists():
            return Response({"detail": "사진 모음이 없어요. 공유 링크나 NAS 앨범을 먼저 넣어 주세요."}, status=400)
        with transaction.atomic():
            criteria = {"period": period} if period else {}
            if isinstance(notes := request.data.get("notes"), dict):  # 키즈노트 알림장 PDF 로 볼 포토북 {text}
                criteria["notes"] = {"text": bool(notes.get("text", True)), "photo_days": bool(notes.get("photo_days", False))}
            book = Book.objects.create(group=m.group, created_by=request.user, prompt=prompt, title=prompt[:40] or "포토북",
                                       criteria=criteria)
            if sources:
                book.sources.set(sources)
            jobs.submit(jobs.run_book, book.id)
        return Response(book_json(book, None, 0), status=201)


class BookDetailView(APIView):
    def get(self, request, book_id):
        jobs.fail_stale()  # 고르는 중 화면이 끊긴 것을 바로 알게
        b = _own_book(request.user, book_id)
        items = list(BookItem.objects.filter(book=b).select_related("photo"))
        exports = list(b.exports.order_by("-created_at")[:5])
        cover = next((it.photo for it in items if it.is_cover), items[0].photo if items else None)
        return Response(book_json(b, cover, len(items)) | {
            "items": [photo_json(it.photo, it.reason) | {"is_cover": it.is_cover} for it in items],
            # 고른 사진이 붙어 있던 키즈노트 알림장·앨범 글 (그날 선생님이 쓴 말)
            "notes": [note_json(n) for n in Note.objects.filter(id__in={it.photo.note_id for it in items if it.photo.note_id})
                      .order_by("date", "id")],
            "exports": [export_json(e) for e in exports],
            "source_ids": list(b.sources.values_list("id", flat=True)),
        })

    def patch(self, request, book_id):
        b = _own_book(request.user, book_id)
        if "title" in request.data:
            b.title = str(request.data["title"]).strip()[:80] or b.title
            b.save(update_fields=["title"])
        return self.get(request, book_id)

    def delete(self, request, book_id):
        _own_book(request.user, book_id).delete()
        return Response(status=204)


class BookItemsView(APIView):
    """포토북 사진 바꾸기: [{photo_id, reason?}] 순서대로 + cover_id"""

    @transaction.atomic
    def put(self, request, book_id):
        b = _own_book(request.user, book_id)
        rows = request.data.get("items")
        if not isinstance(rows, list) or len(rows) > 300:
            return Response({"items": ["사진 목록이 필요해요."]}, status=400)
        ids = [int(r.get("photo_id")) for r in rows if isinstance(r, dict) and str(r.get("photo_id", "")).isdigit()]
        valid = set(Photo.objects.filter(group_id=b.group_id, id__in=ids).values_list("id", flat=True))
        old = dict(BookItem.objects.filter(book=b).values_list("photo_id", "reason"))
        cover = request.data.get("cover_id")
        seen, items = set(), []
        for r in rows:
            pid = int(r.get("photo_id")) if isinstance(r, dict) and str(r.get("photo_id", "")).isdigit() else None
            if pid in valid and pid not in seen:
                seen.add(pid)
                items.append(BookItem(book=b, photo_id=pid, position=len(items),
                                      reason=str(r.get("reason") or old.get(pid, ""))[:300], is_cover=pid == cover))
        if items and not any(it.is_cover for it in items):
            items[0].is_cover = True
        BookItem.objects.filter(book=b).delete()
        BookItem.objects.bulk_create(items)
        return BookDetailView().get(request, book_id)


class BookRetryView(APIView):
    throttle_scope = "curate"
    throttle_classes = [ScopedRateThrottle]

    def post(self, request, book_id):
        b = _own_book(request.user, book_id)
        if b.status in (Book.PENDING, Book.RUNNING):
            return Response({"detail": "아직 고르는 중이에요."}, status=400)
        if request.data.get("prompt"):
            b.prompt = str(request.data["prompt"]).strip()[:300]
            b.criteria = {"period": b.criteria["period"]} if b.criteria.get("period") else {}  # 고른 기간은 그대로
        with transaction.atomic():
            Book.objects.filter(id=b.id).update(status=Book.PENDING, error="", progress="", prompt=b.prompt,
                                                criteria=b.criteria, started_at=timezone.now(), heartbeat_at=timezone.now())
            jobs.submit(jobs.run_book, b.id)
        return Response(status=202)


class ExportCreateView(APIView):
    throttle_scope = "export"
    throttle_classes = [ScopedRateThrottle]

    def post(self, request, book_id):
        b = _own_book(request.user, book_id)
        kind = str(request.data.get("kind", ""))
        if kind not in dict(Export.KINDS):
            return Response({"kind": ["내보낼 곳을 골라 주세요."]}, status=400)
        if b.status != Book.DONE:
            return Response({"detail": "포토북이 아직 완성되지 않았어요."}, status=400)
        if kind != Export.ZIP and nas_of(b.group_id) is None:
            return Response({"detail": "NAS 를 먼저 연결해 주세요 (설정 › NAS)."}, status=400)
        with transaction.atomic():
            e = Export.objects.create(book=b, kind=kind, requested_by=request.user)
            jobs.submit(jobs.run_export, e.id)
        return Response(export_json(e), status=201)


class ExportDetailView(APIView):
    def get(self, request, export_id):
        e = Export.objects.filter(id=export_id, book__group__memberships__user=request.user).first()
        if e is None:
            raise Http404
        return Response(export_json(e))


# ---- 바깥(투게더 커버)에서 가져가는 이번 주 베스트 ------------------------------------

class CoverLinkView(APIView):
    """관리자: 커버 주소 켜기(새 토큰)·끄기. 주소를 아는 누구나 사진 한 장을 볼 수 있으니 필요할 때만"""

    def get(self, request, group_id):
        m = membership(request.user, group_id)
        return Response({"url": _cover_url(request, m.group)})

    def post(self, request, group_id):
        m = owner(request.user, group_id)
        Group.objects.filter(id=m.group.id).update(cover_token=secrets.token_urlsafe(24))
        m.group.refresh_from_db(fields=["cover_token"])
        return Response({"url": _cover_url(request, m.group)})

    def delete(self, request, group_id):
        m = owner(request.user, group_id)
        Group.objects.filter(id=m.group.id).update(cover_token="")
        return Response(status=204)


def _cover_url(request, group) -> str | None:
    if not group.cover_token:
        return None
    origin = settings.PUBLIC_WEB_ORIGIN or request.build_absolute_uri("/").rstrip("/")
    return f"{origin}/api/public/cover/{group.cover_token}"


class PublicCoverView(APIView):
    """GET /api/public/cover/<토큰> → 가장 최근 완성된 포토북의 커버 사진 (없으면 가장 최근 사진)으로 넘긴다.
    투게더 같은 앱이 이 주소를 커버 이미지로 쓰면 새 포토북이 나올 때마다 저절로 바뀐다."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, token):
        if len(token) < 20:
            raise Http404
        group = get_object_or_404(Group, cover_token=token)
        item = (BookItem.objects.filter(book__group=group, book__status=Book.DONE, is_cover=True)
                .select_related("photo").order_by("-book__finished_at").first())
        photo = item.photo if item else Photo.objects.filter(group=group).exclude(key="").order_by("-taken_at").first()
        if photo is None:
            raise Http404
        resp = HttpResponseRedirect(storage.url_for(photo.edited_key or photo.key))
        resp["Cache-Control"] = "public, max-age=600"
        return resp
