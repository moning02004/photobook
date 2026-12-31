from django.db import models

from apps.groups.models import Group
from apps.photos.crypto import EncryptedTextField


class KidsnoteAccount(models.Model):
    """그룹의 키즈노트 계정 하나 (관리자만 넣고 고친다). 아이디·비밀번호·세션은 암호화해 둔다.

    아이마다 사진 모음(Source kind=kidsnote) 하나. 알림장·앨범 글은 Note, 첨부 사진은 Photo(note=…).
    nas_save: 가져온 사진을 NAS 의 '키즈노트' 앨범에도 넣기 (off · albums=앨범 사진만 · all=알림장 사진까지)
    """
    NAS_OFF, NAS_ALBUMS, NAS_ALL = "off", "albums", "all"
    NAS_CHOICES = [(NAS_OFF, "넣지 않기"), (NAS_ALBUMS, "앨범 사진만"), (NAS_ALL, "알림장 사진까지")]

    group = models.OneToOneField(Group, on_delete=models.CASCADE, related_name="kidsnote")
    username = EncryptedTextField()
    password = EncryptedTextField()
    session = EncryptedTextField(blank=True, default="")
    nas_save = models.CharField(max_length=10, choices=NAS_CHOICES, default=NAS_ALBUMS)
    nas_album_name = models.CharField(max_length=80, default="키즈노트")
    nas_album_id = models.BigIntegerField(null=True, blank=True)   # 찾았거나 만든 앨범 (지워졌으면 다시 찾는다)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def client(self):
        from apps.kidsnote.client import Client

        def keep(sid: str):
            self.session = sid
            if self.pk:
                KidsnoteAccount.objects.filter(pk=self.pk).update(session=sid)  # 필드가 암호화한다

        return Client(self.username, self.password, session=self.session, on_session=keep)


def kidsnote_of(group_id: int) -> KidsnoteAccount | None:
    return KidsnoteAccount.objects.filter(group_id=group_id).first()
