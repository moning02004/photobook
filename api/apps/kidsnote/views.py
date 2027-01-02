"""키즈노트 연결 (관리자만 넣고 고친다). 아이디·비밀번호는 돌려주지 않는다."""
from datetime import date

from django.db.models import Exists, OuterRef, Q
from django.http import Http404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.groups.access import membership, owner
from apps.kidsnote import collect
from apps.kidsnote.client import Client, KidsnoteError
from apps.kidsnote.models import Collection, KidsnoteAccount, kidsnote_of
from apps.photos.models import Source
from apps.photos.serializers import source_json


def account_json(a: KidsnoteAccount | None) -> dict | None:
    if a is None:
        return None
    name = a.username
    masked = name[:2] + "•" * max(1, len(name) - 2) if len(name) > 2 else "••"
    return {"username": masked, "nas_save": a.nas_save, "nas_album_name": a.nas_album_name,
            "last_ok_at": a.last_ok_at.isoformat() if a.last_ok_at else None, "last_error": a.last_error}


def _children(account: KidsnoteAccount, group_id: int) -> list[dict]:
    added = set(Source.objects.filter(group_id=group_id, kind=Source.KIDSNOTE).values_list("child_id", flat=True))
    return [{"id": c.id, "name": c.name, "center": c.center, "class_name": c.class_name, "enrollment": c.enrollment,
             "added": c.id in added} for c in account.client().children()]


class KidsnoteView(APIView):
    throttle_scope = "login"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "PUT" else super().get_throttles()

    def get(self, request, group_id):
        membership(request.user, group_id)
        return Response({"kidsnote": account_json(kidsnote_of(group_id))})

    def put(self, request, group_id):
        """연결·고치기: 아이디·비밀번호를 바꾸면 로그인해 본다. NAS 앨범 설정만 바꿀 때는 비밀번호를 비워도 된다"""
        m = owner(request.user, group_id)
        a = kidsnote_of(group_id)
        d = request.data
        username = str(d.get("username", "")).strip()[:150] or (a.username if a else "")
        password = str(d.get("password", "")) or (a.password if a and a.username == username else "")
        if not username or not password:
            return Response({"username": ["키즈노트 아이디와 비밀번호를 넣어 주세요."]}, status=400)
        nas_save = str(d.get("nas_save") or (a.nas_save if a else KidsnoteAccount.NAS_ALBUMS))
        if nas_save not in dict(KidsnoteAccount.NAS_CHOICES):
            return Response({"nas_save": ["NAS 저장 방법을 골라 주세요."]}, status=400)
        album = str(d.get("nas_album_name") or (a.nas_album_name if a else "키즈노트")).strip()[:80] or "키즈노트"
        relogin = a is None or a.username != username or a.password != password
        session = a.session if a else ""
        if relogin:
            client = Client(username, password)
            try:
                client.login()
                client.check()
            except KidsnoteError as e:
                return Response({"detail": str(e)}, status=400)
            session = client.session
        a = a or KidsnoteAccount(group=m.group)
        if a.nas_album_name != album:
            a.nas_album_id = None  # 다른 이름이면 그 이름으로 다시 찾는다
        a.username, a.password, a.session, a.nas_save, a.nas_album_name = username, password, session, nas_save, album
        if relogin:
            a.last_ok_at, a.last_error = timezone.now(), ""
        a.save()
        try:
            children = _children(a, group_id)
        except KidsnoteError as e:
            return Response({"kidsnote": account_json(a), "children": [], "detail": str(e)})
        return Response({"kidsnote": account_json(a), "children": children})

    def delete(self, request, group_id):
        """연결 끊기: 계정만 지운다 (가져온 사진·글은 남는다. 지우려면 사진 모음을 지운다)"""
        owner(request.user, group_id)
        KidsnoteAccount.objects.filter(group_id=group_id).delete()
        return Response(status=204)


class KidsnoteChildrenView(APIView):
    def get(self, request, group_id):
        owner(request.user, group_id)
        a = kidsnote_of(group_id)
        if a is None:
            return Response({"detail": "키즈노트 연결이 없어요."}, status=400)
        try:
            return Response(_children(a, group_id))
        except KidsnoteError as e:
            KidsnoteAccount.objects.filter(id=a.id).update(last_error=str(e)[:300])
            return Response({"detail": str(e)}, status=400)

    def post(self, request, group_id):
        """아이 하나를 사진 모음으로: {child_id, weekly_best?}"""
        m = owner(request.user, group_id)
        a = kidsnote_of(group_id)
        if a is None:
            return Response({"detail": "키즈노트를 먼저 연결해 주세요."}, status=400)
        try:
            child_id = int(request.data.get("child_id"))
        except (TypeError, ValueError):
            return Response({"child_id": ["아이를 골라 주세요."]}, status=400)
        if Source.objects.filter(group=m.group, kind=Source.KIDSNOTE, child_id=child_id).exists():
            return Response({"detail": "이미 넣은 아이예요."}, status=400)
        try:
            child = next((c for c in a.client().children() if c.id == child_id), None)
        except KidsnoteError as e:
            return Response({"detail": str(e)}, status=400)
        if child is None:
            return Response({"child_id": ["이 계정에서 찾을 수 없는 아이예요."]}, status=400)
        src = Source(group=m.group, kind=Source.KIDSNOTE, name=child.name[:80], child_id=child.id,
                     enrollment_id=child.enrollment, created_by=request.user,
                     weekly_best=bool(request.data.get("weekly_best", False)))
        src.save()  # synced_at 이 비어 있어 전용 일꾼이 1분 안에 가져오기 시작한다
        return Response(source_json(src, 0), status=201)


# ---- 수집 ------------------------------------------------------------------------

def collection_json(c: Collection) -> dict:
    return {"id": c.id, "source_id": c.source_id, "child": c.source.name, "start": c.start.isoformat() if c.start else None,
            "end": c.end.isoformat() if c.end else None, "status": c.status, "stop_requested": c.stop_requested,
            "notes": c.notes, "photos": c.photos, "current_date": c.current_date.isoformat() if c.current_date else None,
            "error": c.error, "created_at": c.created_at.isoformat(),
            "created_by": (c.created_by.first_name or c.created_by.username) if c.created_by else None,
            "finished_at": c.finished_at.isoformat() if c.finished_at else None}


def _day(v) -> date | None:
    if not v:
        return None
    return date.fromisoformat(str(v)[:10])


class CollectionListView(APIView):
    def get(self, request, group_id):
        membership(request.user, group_id)
        collect.settle_stops()
        rows = Collection.objects.filter(source__group_id=group_id).select_related("source", "created_by").order_by("-created_at")[:20]
        return Response([collection_json(c) for c in rows])

    def post(self, request, group_id):
        """{source_id, start?, end?} — 기간을 비우면 처음부터·지금까지"""
        m = owner(request.user, group_id)
        if kidsnote_of(group_id) is None:
            return Response({"detail": "키즈노트를 먼저 연결해 주세요."}, status=400)
        src = Source.objects.filter(id=request.data.get("source_id"), group=m.group, kind=Source.KIDSNOTE).first()
        if src is None:
            return Response({"source_id": ["아이를 골라 주세요."]}, status=400)
        try:
            start, end = _day(request.data.get("start")), _day(request.data.get("end"))
        except ValueError:
            return Response({"start": ["날짜를 확인해 주세요."]}, status=400)
        if start and end and end < start:
            return Response({"end": ["끝나는 날이 시작하는 날보다 앞이에요."]}, status=400)
        if Collection.objects.filter(source=src, status__in=[Collection.PENDING, Collection.RUNNING]).exists():
            return Response({"detail": "이 아이는 이미 수집하고 있어요. 끝나거나 중단한 뒤에 해 주세요."}, status=400)
        c = Collection.objects.create(source=src, start=start, end=end, created_by=request.user)
        c.source = src
        return Response(collection_json(c), status=201)  # 전용 일꾼이 1분 안에 시작한다


class CollectionStopView(APIView):
    def post(self, request, collection_id):
        c = Collection.objects.select_related("source").filter(id=collection_id).first()
        if c is None:
            raise Http404
        owner(request.user, c.source.group_id)
        if c.status == Collection.PENDING:
            Collection.objects.filter(id=c.id, status=Collection.PENDING).update(
                status=Collection.STOPPED, stop_requested=True, finished_at=timezone.now())
        elif c.status == Collection.RUNNING:
            Collection.objects.filter(id=c.id).update(stop_requested=True)  # 지금 알림장까지 하고 멈춘다
            collect.settle_stops()  # 맡은 일꾼이 없으면(서버를 다시 띄움) 바로 멈춤
        c.refresh_from_db()
        return Response(collection_json(c))


# ---- 알림장: 글과 그 사진 (그룹 멤버 모두) ---------------------------------------------

def note_items(rows, only: set[int] | None = None) -> list[dict]:
    """글 + 그 사진 + 생활 기록·공감·댓글 수 (있는 것만). 쿼리는 글 수와 상관없이 한 번 더.
    only: 이 사진만 (AI 가 고른 포토북의 사진)"""
    from apps.kidsnote.extra import extract
    from apps.photos.models import Photo
    from apps.photos.serializers import note_json, photo_json
    photos: dict[int, list] = {}
    qs = Photo.objects.filter(note_id__in=[n.id for n in rows]).exclude(key="")
    if only is not None:
        qs = qs.filter(id__in=only)
    for p in qs.order_by("taken_at", "id"):
        photos.setdefault(p.note_id, []).append(photo_json(p))
    return [note_json(n) | {"source_id": n.source_id, "child": n.source.name, "photos": photos.get(n.id, [])}
            | extract(n.raw) for n in rows]


def _day_param(request, name):
    v = request.query_params.get(name)
    if not v:
        return None
    return date.fromisoformat(v)  # 잘못되면 ValueError


class NoteListView(APIView):
    """GET ?source=&kind=report|album&q=&from=&to=&ids=1,2&before=<날짜>_<번호>&limit=  (최신순, 그룹 멤버)
    from·to·ids 는 PDF 로 여러 날 한꺼번에 뽑을 때 (limit 최대 100, order=asc 면 after=<날짜>_<번호> 로 다음 쪽).
    PDF 고르기: photos=none (사진 빼기) · text=0 (글·생활 기록 빼기, 사진 없는 날은 빠짐) · photo_days=1 (사진 없는 날 빼기)
    · book=<포토북> (그 포토북이 고른 사진만, 기간·아이는 포토북 것). 본문이 암호화돼 있어 검색(q)은 읽어서 거른다"""
    PAGE = 20

    def get(self, request, group_id):
        membership(request.user, group_id)
        from apps.photos.models import Note, Photo
        qs = Note.objects.filter(source__group_id=group_id).select_related("source")
        only = None
        if (bid := request.query_params.get("book")) and bid.isdigit():
            from apps.photos.models import Book
            book = Book.objects.filter(id=int(bid), group_id=group_id).first()
            if not book:
                return Response({"detail": "포토북이 없어요."}, status=404)
            only = set(book.items.values_list("photo_id", flat=True))
            if sids := list(book.sources.values_list("id", flat=True)):
                qs = qs.filter(source_id__in=sids)
            c = book.criteria or {}
            if c.get("start"):
                qs = qs.filter(date__gte=date.fromisoformat(c["start"]))
            if c.get("end"):
                qs = qs.filter(date__lte=date.fromisoformat(c["end"]))
        no_photos = request.query_params.get("photos") == "none"
        no_text = request.query_params.get("text") == "0"
        if no_photos and no_text:
            return Response({"detail": "사진이나 글 중 하나는 넣어 주세요."}, status=400)
        if no_photos:
            only = set()
        photo_days = no_text or request.query_params.get("photo_days") == "1"
        if photo_days and no_photos:
            return Response({"detail": "사진을 빼면 사진 있는 날만 고를 수 없어요."}, status=400)
        if photo_days:  # 사진이 있는 날만 (AI 가 고른 포토북이면 고른 사진이 있는 날만)
            has = Photo.objects.filter(note_id=OuterRef("pk")).exclude(key="")
            if only is not None:
                has = has.filter(id__in=only)
            qs = qs.filter(Exists(has))
        if (sid := request.query_params.get("source")) and sid.isdigit():
            qs = qs.filter(source_id=int(sid))
        if (kind := request.query_params.get("kind")) in (Note.REPORT, Note.ALBUM):
            qs = qs.filter(kind=kind)
        try:
            if d := _day_param(request, "from"):
                qs = qs.filter(date__gte=d)
            if d := _day_param(request, "to"):
                qs = qs.filter(date__lte=d)
        except ValueError:
            return Response({"from": ["날짜가 잘못됐어요."]}, status=400)
        if ids := request.query_params.get("ids"):
            qs = qs.filter(id__in=[int(x) for x in ids.split(",") if x.strip().isdigit()][:100])
        if (before := request.query_params.get("before")) and "_" in before:
            day, _, nid = before.partition("_")
            try:
                d = date.fromisoformat(day)
                qs = qs.filter(Q(date__lt=d) | Q(date=d, id__lt=int(nid)))
            except ValueError:
                return Response({"before": ["다음 쪽 값이 잘못됐어요."]}, status=400)
        if (after := request.query_params.get("after")) and "_" in after:
            day, _, nid = after.partition("_")
            try:
                d = date.fromisoformat(day)
                qs = qs.filter(Q(date__gt=d) | Q(date=d, id__gt=int(nid)))
            except ValueError:
                return Response({"after": ["다음 쪽 값이 잘못됐어요."]}, status=400)
        try:
            limit = max(1, min(100, int(request.query_params.get("limit") or self.PAGE)))
        except ValueError:
            limit = self.PAGE
        q = " ".join(str(request.query_params.get("q") or "").split()).lower()
        order = ("date", "id") if request.query_params.get("order") == "asc" else ("-date", "-id")
        rows, more = [], False
        for n in qs.order_by(*order).iterator(chunk_size=200):
            if q and q not in f"{n.title} {n.content} {n.author}".lower():
                continue
            if len(rows) == limit:
                more = True
                break
            rows.append(n)
        items = note_items(rows, only)
        if no_text:
            items = [n | {"content": "", "records": []} for n in items]
        data = {"items": items,
                "next": f"{rows[-1].date.isoformat()}_{rows[-1].id}" if more and rows else None,
                "more": more}
        if not before and not after:  # 첫 쪽에만: 모은 양
            from django.db.models import Count, Max, Min
            base = Note.objects.filter(source__group_id=group_id)
            agg = base.aggregate(notes=Count("id"), first=Min("date"), last=Max("date"))
            data["stats"] = {"notes": agg["notes"], "reports": base.filter(kind=Note.REPORT).count(),
                             "albums": base.filter(kind=Note.ALBUM).count(),
                             "photos": Photo.objects.filter(group_id=group_id, source__kind=Source.KIDSNOTE).exclude(key="").count(),
                             "first": agg["first"].isoformat() if agg["first"] else None,
                             "last": agg["last"].isoformat() if agg["last"] else None}
        return Response(data)


class NoteDetailView(APIView):
    """GET: 알림장 하나 + 앞뒤 글 번호 (날짜순, 같은 그룹)"""

    def get(self, request, note_id):
        from apps.photos.models import Note
        n = Note.objects.select_related("source").filter(id=note_id).first()
        if n is None:
            raise Http404
        membership(request.user, n.source.group_id)
        same = Note.objects.filter(source__group_id=n.source.group_id)
        newer = same.filter(Q(date__gt=n.date) | Q(date=n.date, id__gt=n.id)).order_by("date", "id").values_list("id", flat=True).first()
        older = same.filter(Q(date__lt=n.date) | Q(date=n.date, id__lt=n.id)).order_by("-date", "-id").values_list("id", flat=True).first()
        return Response(note_items([n])[0] | {"newer": newer, "older": older})


# ---- 관리자 페이지: NAS 에 올리기 ------------------------------------------------------

class KidsnoteNasView(APIView):
    """GET 상태 · PATCH {nas_save?, nas_album_name?} · POST {redo?, delete_album?} 올리기 시작 (관리자만)"""

    def _account(self, request, group_id):
        owner(request.user, group_id)
        a = kidsnote_of(group_id)
        if a is None:
            raise Http404
        return a

    def _json(self, a):
        from apps.kidsnote import nas as kidsnote_nas
        from apps.synology.models import nas_of
        return {"nas_save": a.nas_save, "nas_album_name": a.nas_album_name, "nas_connected": nas_of(a.group_id) is not None,
                **kidsnote_nas.status(a)}

    def get(self, request, group_id):
        return Response(self._json(self._account(request, group_id)))

    def patch(self, request, group_id):
        a = self._account(request, group_id)
        d = request.data
        if "nas_save" in d:
            if d["nas_save"] not in dict(KidsnoteAccount.NAS_CHOICES):
                return Response({"nas_save": ["NAS 저장 방법을 골라 주세요."]}, status=400)
            a.nas_save = d["nas_save"]
        if "nas_album_name" in d:
            name = " ".join(str(d["nas_album_name"] or "").split())[:80]
            if not name:
                return Response({"nas_album_name": ["앨범 이름을 넣어 주세요."]}, status=400)
            if name != a.nas_album_name:
                a.nas_album_id = None  # 새 이름으로 찾거나 만든다
            a.nas_album_name = name
        a.save(update_fields=["nas_save", "nas_album_name", "nas_album_id", "updated_at"])
        return Response(self._json(a))

    def post(self, request, group_id):
        from apps.kidsnote import nas as kidsnote_nas
        from apps.synology.models import nas_of
        a = self._account(request, group_id)
        if nas_of(group_id) is None:
            return Response({"detail": "NAS 연결이 없어요. 설정에서 NAS 를 먼저 연결해 주세요."}, status=400)
        if a.nas_save == KidsnoteAccount.NAS_OFF:
            return Response({"detail": "NAS 에 넣지 않기로 돼 있어요. 올릴 사진을 먼저 골라 주세요."}, status=400)
        redo = bool(request.data.get("redo"))
        if not kidsnote_nas.start_upload(a, redo=redo, delete_album=redo and bool(request.data.get("delete_album"))):
            return Response({"detail": "이미 NAS 에 올리고 있어요."}, status=400)
        a.refresh_from_db()
        return Response(self._json(a), status=202)


class KidsnoteNasStopView(APIView):
    """POST: 관리자 'NAS 에 올리기' 중단 (지금 사진까지 올리고 멈춘다. 올린 것은 남는다)"""

    def post(self, request, group_id):
        from apps.kidsnote import nas as kidsnote_nas
        owner(request.user, group_id)
        a = kidsnote_of(group_id)
        if a is None:
            raise Http404
        kidsnote_nas.request_stop(a)
        a.refresh_from_db()
        return Response(KidsnoteNasView()._json(a))
