import secrets

from django.contrib.auth.models import User
from django.db import models

# 헷갈리는 글자(0/O, 1/I/L) 없이
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def new_invite_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


class Group(models.Model):
    """가족 그룹. NAS 연결·사진·포토북은 모두 그룹 단위로 나뉜다."""
    name = models.CharField(max_length=40)
    invite_code = models.CharField(max_length=12, unique=True, default=new_invite_code)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    # 투게더 커버처럼 바깥에서 '이번 주 베스트' 사진을 가져갈 때 쓰는 비밀 주소 토큰 (비면 꺼짐)
    cover_token = models.CharField(max_length=48, blank=True, default="", db_index=True)
    members = models.ManyToManyField(User, through="Membership", related_name="photo_groups")

    def __str__(self):
        return self.name


class Membership(models.Model):
    OWNER, MEMBER = "owner", "member"
    ROLES = [(OWNER, "관리자"), (MEMBER, "멤버")]

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=ROLES, default=MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)
    # 로그인하면 마지막에 쓴 그룹으로 간다
    last_used_at = models.DateTimeField(null=True, blank=True)
    # 홈의 '새 사진이 올라왔어요' — 이 시각 뒤에 들어온 사진이 새 사진
    photos_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["group", "user"], name="uq_membership_group_user")]

    def __str__(self):
        return f"{self.user} @ {self.group} ({self.role})"
