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
    nas_started_at = models.DateTimeField(null=True, blank=True)  # 관리자가 누른 'NAS 에 올리기'가 도는 중
    nas_finished_at = models.DateTimeField(null=True, blank=True)
    nas_error = models.CharField(max_length=300, blank=True)
    nas_stop_requested = models.BooleanField(default=False)  # 관리자가 중단을 눌렀다 (지금 사진까지 하고 멈춘다)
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


class Collection(models.Model):
    """관리자가 정한 기간의 알림장·앨범 모으기 한 번 (키즈노트 전용 일꾼이 하나씩, 알림장 사이 1분씩 쉬며).
    중단하면 지금 글까지 하고 멈춘다. 이미 받은 사진은 다시 받지 않아 같은 기간을 다시 해도 이어서 된다."""
    PENDING, RUNNING, DONE, STOPPED, FAILED = "pending", "running", "done", "stopped", "failed"

    source = models.ForeignKey("photos.Source", on_delete=models.CASCADE, related_name="collections")
    start = models.DateField(null=True, blank=True)   # 비면 처음부터
    end = models.DateField(null=True, blank=True)     # 비면 지금까지
    status = models.CharField(max_length=10, default=PENDING)
    stop_requested = models.BooleanField(default=False)
    notes = models.PositiveIntegerField(default=0)     # 넣거나 고친 글
    photos = models.PositiveIntegerField(default=0)    # 새로 받은 사진
    current_date = models.DateField(null=True, blank=True)  # 지금 보는 글의 날짜
    error = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"], name="ix_collection_status")]
