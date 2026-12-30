from django.db import models

from apps.groups.models import Group
from apps.photos.crypto import EncryptedTextField


class NasConnection(models.Model):
    """그룹의 시놀로지 NAS 계정 하나 (관리자만 넣고 고친다). 비밀번호·세션은 암호화해 둔다.

    Synology Photos 개인 공간을 읽고, 포토북 결과로 앨범을 만들거나 폴더에 올린다.
    2단계 인증을 켠 계정은 자동으로 로그인할 수 없어, 이 앱 전용 계정(사진 폴더 읽기·쓰기만)을 권한다.
    """
    group = models.OneToOneField(Group, on_delete=models.CASCADE, related_name="nas")
    base_url = models.CharField(max_length=300)
    account = models.CharField(max_length=150)
    password = EncryptedTextField()
    session = EncryptedTextField(blank=True, default="")
    verify_ssl = models.BooleanField(default=True)
    # 포토북을 올릴 NAS 폴더 (File Station 경로). 개인 공간이면 /home/Photos/… 가 Synology Photos 에 보인다
    upload_folder = models.CharField(max_length=300, default="/home/Photos/Photobook")
    last_ok_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def client(self):
        from apps.synology.client import Client

        def keep(sid: str):
            self.session = sid
            NasConnection.objects.filter(pk=self.pk).update(session=sid)  # 필드가 암호화한다

        return Client(self.base_url, self.account, self.password, sid=self.session, verify=self.verify_ssl,
                      on_session=keep if self.pk else None)

    def __str__(self):
        return f"{self.account}@{self.base_url}"


def nas_of(group_id: int) -> NasConnection | None:
    """그룹의 NAS 연결 (없으면 None). 역방향 OneToOne 의 '없음 예외'를 피해 한 번만 묻는다"""
    return NasConnection.objects.filter(group_id=group_id).first()
