from django.http import Http404
from rest_framework.exceptions import PermissionDenied

from apps.groups.models import Membership


def membership(user, group_id) -> Membership:
    """내가 속한 그룹이면 그 멤버십, 아니면 404 (남의 그룹이 있는지도 알려주지 않는다)"""
    m = Membership.objects.select_related("group").filter(group_id=group_id, user=user).first()
    if m is None:
        raise Http404
    return m


def owner(user, group_id) -> Membership:
    m = membership(user, group_id)
    if m.role != Membership.OWNER:
        raise PermissionDenied("그룹 관리자만 할 수 있어요.")
    return m
