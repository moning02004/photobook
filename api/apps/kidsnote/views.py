"""키즈노트 연결 (관리자만 넣고 고친다). 아이디·비밀번호는 돌려주지 않는다."""
from django.db import transaction
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.groups.access import membership, owner
from apps.kidsnote.client import Client, KidsnoteError
from apps.kidsnote.models import KidsnoteAccount, kidsnote_of
from apps.photos import jobs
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
        with transaction.atomic():
            src.save()
            jobs.submit(jobs.sync_source, src.id)
        return Response(source_json(src, 0), status=201)
