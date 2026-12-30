from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.groups.access import membership, owner
from apps.groups.models import Group, Membership, new_invite_code


def group_json(m: Membership, member_count: int | None = None) -> dict:
    g = m.group
    data = {"id": g.id, "name": g.name, "role": m.role,
            "last_used_at": m.last_used_at.isoformat() if m.last_used_at else None,
            "member_count": member_count if member_count is not None else g.memberships.count()}
    if m.role == Membership.OWNER:
        data["invite_code"] = g.invite_code
    return data


def member_json(m: Membership) -> dict:
    return {"user_id": m.user_id, "username": m.user.username, "name": m.user.first_name or m.user.username,
            "role": m.role, "joined_at": m.joined_at.isoformat()}


def _name(request) -> str | None:
    name = str(request.data.get("name", "")).strip()[:40]
    return name or None


class GroupListView(APIView):
    """내 그룹 목록 (마지막에 쓴 순) / 새 그룹 만들기 (만든 사람이 관리자)"""

    def get(self, request):
        ms = (Membership.objects.filter(user=request.user).select_related("group")
              .annotate(n=Count("group__memberships")).order_by("-last_used_at", "-joined_at"))
        return Response([group_json(m, m.n) for m in ms])

    @transaction.atomic
    def post(self, request):
        name = _name(request)
        if not name:
            return Response({"name": ["그룹 이름을 적어 주세요."]}, status=400)
        g = Group.objects.create(name=name, created_by=request.user)
        m = Membership.objects.create(group=g, user=request.user, role=Membership.OWNER, last_used_at=timezone.now())
        return Response(group_json(m, 1), status=201)


class GroupDetailView(APIView):
    def get(self, request, group_id):
        return Response(group_json(membership(request.user, group_id)))

    def patch(self, request, group_id):
        m = owner(request.user, group_id)
        name = _name(request)
        if not name:
            return Response({"name": ["그룹 이름을 적어 주세요."]}, status=400)
        m.group.name = name
        m.group.save(update_fields=["name"])
        return Response(group_json(m))

    def delete(self, request, group_id):
        m = owner(request.user, group_id)
        m.group.delete()  # 사진·포토북도 같이 지워진다 (파일은 photos 신호가 지운다)
        return Response(status=204)


class GroupUseView(APIView):
    """이 그룹을 지금 쓴다 → 다음 로그인 때 이 그룹으로"""

    def post(self, request, group_id):
        m = membership(request.user, group_id)
        m.last_used_at = timezone.now()
        m.save(update_fields=["last_used_at"])
        return Response(status=204)


class JoinView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"  # 초대 코드 맞히기를 막는다

    def post(self, request):
        code = "".join(ch for ch in str(request.data.get("code", "")).upper() if ch.isalnum())
        g = Group.objects.filter(invite_code=code).first() if code else None
        if g is None:
            return Response({"code": ["초대 코드를 다시 확인해 주세요."]}, status=400)
        m, _ = Membership.objects.get_or_create(group=g, user=request.user)
        m.last_used_at = timezone.now()
        m.save(update_fields=["last_used_at"])
        return Response(group_json(m), status=201)


class InviteCodeView(APIView):
    """초대 코드 새로 만들기 (예전 코드는 더 못 쓴다)"""

    def post(self, request, group_id):
        m = owner(request.user, group_id)
        for _ in range(5):
            try:
                m.group.invite_code = new_invite_code()
                m.group.save(update_fields=["invite_code"])
                break
            except IntegrityError:
                continue
        return Response(group_json(m))


class MemberListView(APIView):
    def get(self, request, group_id):
        membership(request.user, group_id)
        ms = Membership.objects.filter(group_id=group_id).select_related("user").order_by("joined_at")
        return Response([member_json(m) for m in ms])

    def post(self, request, group_id):
        """관리자가 아이디로 멤버를 지정해 넣는다"""
        owner(request.user, group_id)
        username = str(request.data.get("username", "")).strip()
        user = User.objects.filter(username__iexact=username, is_active=True).first() if username else None
        if user is None:
            return Response({"username": ["그 아이디의 사용자가 없어요. 먼저 한 번 로그인해야 해요."]}, status=400)
        m, created = Membership.objects.get_or_create(group_id=group_id, user=user)
        if not created:
            return Response({"username": ["이미 이 그룹의 멤버예요."]}, status=400)
        return Response(member_json(m), status=201)


class MemberDetailView(APIView):
    def patch(self, request, group_id, user_id):
        """관리자 넘기기·추가 (role)"""
        owner(request.user, group_id)
        role = request.data.get("role")
        if role not in (Membership.OWNER, Membership.MEMBER):
            return Response({"role": ["owner 또는 member"]}, status=400)
        m = Membership.objects.select_related("user").filter(group_id=group_id, user_id=user_id).first()
        if m is None:
            return Response(status=404)
        if role == Membership.MEMBER and m.role == Membership.OWNER and \
                Membership.objects.filter(group_id=group_id, role=Membership.OWNER).count() == 1:
            return Response({"detail": "관리자가 한 명은 있어야 해요."}, status=400)
        m.role = role
        m.save(update_fields=["role"])
        return Response(member_json(m))

    def delete(self, request, group_id, user_id):
        """관리자가 내보내기, 또는 내가 나가기"""
        me = membership(request.user, group_id)
        if int(user_id) != request.user.id and me.role != Membership.OWNER:
            return Response({"detail": "그룹 관리자만 내보낼 수 있어요."}, status=403)
        m = Membership.objects.filter(group_id=group_id, user_id=user_id).first()
        if m is None:
            return Response(status=404)
        owners = Membership.objects.filter(group_id=group_id, role=Membership.OWNER).count()
        others = Membership.objects.filter(group_id=group_id).exclude(user_id=user_id).count()
        if m.role == Membership.OWNER and owners == 1 and others > 0:
            return Response({"detail": "다른 멤버에게 관리자를 넘긴 뒤에 나갈 수 있어요."}, status=400)
        if others == 0:
            m.group.delete()  # 마지막 사람이 나가면 그룹도 없앤다
        else:
            m.delete()
        return Response(status=204)
