"""사진 모음(출처)·사진·포토북.

사진 원본은 NAS 에 그대로 두고, 여기에는 화면·AI 용 작은 사본(webp 1600px + 480px)과 정보만 둔다.
직접 올린 사진만 원본을 버킷에 둔다.
"""
from django.contrib.auth.models import User
from django.db import models

from apps.groups.models import Group
from apps.photos.crypto import EncryptedTextField


class Source(models.Model):
    """사진을 가져오는 곳 하나"""
    SHARE, ALBUM, LIBRARY, UPLOAD, KIDSNOTE = "share", "album", "library", "upload", "kidsnote"
    KINDS = [(SHARE, "공유 링크"), (ALBUM, "NAS 앨범"), (LIBRARY, "NAS 개인 공간 전체"), (UPLOAD, "직접 올림"),
             (KIDSNOTE, "키즈노트")]

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="sources")
    kind = models.CharField(max_length=10, choices=KINDS)
    name = models.CharField(max_length=80)
    # 공유 링크 전체 주소 (passphrase 가 곧 열쇠라 암호화). 같은 링크 막기는 link_index 로
    link = EncryptedTextField(blank=True, default="")
    link_index = models.CharField(max_length=40, blank=True, default="", db_index=True)
    album_id = models.BigIntegerField(null=True, blank=True)
    # 키즈노트: 아이 번호와 원 등록 번호 (요청 머리에 넣는다)
    child_id = models.BigIntegerField(null=True, blank=True)
    enrollment_id = models.BigIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    # 새 사진 확인
    synced_at = models.DateTimeField(null=True, blank=True)
    sync_status = models.CharField(max_length=10, default="idle")  # idle | running | failed
    sync_started_at = models.DateTimeField(null=True, blank=True)
    sync_error = models.CharField(max_length=300, blank=True)
    # 공유 링크·앨범을 마지막으로 다 훑었을 때 NAS 에 있던 사진 수와 빼고 온 동영상 수 (가져온 수와 견주어 보여 준다)
    remote_count = models.IntegerField(null=True, blank=True)
    video_count = models.IntegerField(null=True, blank=True)
    # 가장 최근에 찍힌 사진 시각 — 다음 확인은 이것보다 조금 앞부터만 본다
    newest_taken_at = models.DateTimeField(null=True, blank=True)
    # 매주 이 모음에서 '이번 주 베스트'를 자동으로 만든다
    weekly_best = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["group", "link_index"], condition=~models.Q(link_index=""),
                                               name="uq_source_group_link")]

    def __str__(self):
        return f"{self.name} ({self.kind})"


class Note(models.Model):
    """키즈노트 알림장·앨범 한 편: 그날 선생님이 쓴 글 (본문은 암호화). 사진은 Photo.note 로 붙는다"""
    REPORT, ALBUM = "report", "album"
    KINDS = [(REPORT, "알림장"), (ALBUM, "앨범")]

    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name="notes")
    kind = models.CharField(max_length=10, choices=KINDS)
    external_id = models.BigIntegerField()
    date = models.DateField(db_index=True)
    title = models.CharField(max_length=200, blank=True)
    content = EncryptedTextField(blank=True, default="")
    author = models.CharField(max_length=80, blank=True)
    modified = models.CharField(max_length=80, blank=True)   # 바뀌었는지 보는 값
    # 키즈노트가 준 글 정보 그대로 (JSON, 암호화 · 사진 목록은 뺌). 생활 기록·공감 수 등은 여기서 읽는다 (apps.kidsnote.extra)
    raw = EncryptedTextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "kind", "external_id"], name="uq_note_source_kind_ext")]


class Photo(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="photos")
    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name="photos")
    # NAS 사진 번호 (직접 올린 사진은 없음)
    external_id = models.BigIntegerField(null=True, blank=True)
    cache_key = models.CharField(max_length=80, blank=True)
    filename = models.CharField(max_length=255)
    taken_at = models.DateTimeField(db_index=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    filesize = models.BigIntegerField(default=0)
    # 버킷 키: 화면용(1600px) · 작은 것(480px) · 직접 올린 원본 · 보정한 것
    key = models.CharField(max_length=200, blank=True)
    thumb_key = models.CharField(max_length=200, blank=True)
    original_key = models.CharField(max_length=200, blank=True)
    edited_key = models.CharField(max_length=200, blank=True)
    edit = models.JSONField(null=True, blank=True)  # 보정 값 (다시 고칠 때 그대로 불러온다)
    tags = models.JSONField(default=list, blank=True)
    people = models.JSONField(default=list, blank=True)
    # 고르기 전에 미리 재 두는 값 (한 번만 잰다)
    sharpness = models.FloatField(null=True, blank=True)
    dhash = models.CharField(max_length=16, blank=True, db_index=True)
    # AI 가 매긴 점수(0~10)와 한 줄 설명 — 모델이 같으면 다시 매기지 않는다
    ai_score = models.FloatField(null=True, blank=True)
    ai_caption = models.CharField(max_length=300, blank=True)
    ai_model = models.CharField(max_length=80, blank=True)
    added_at = models.DateTimeField(auto_now_add=True, db_index=True)
    uploaded_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # 키즈노트: 이 사진이 붙어 있던 알림장·앨범, NAS '키즈노트' 앨범에 넣으려고 올린 파일과 그 NAS 사진 번호
    note = models.ForeignKey("Note", null=True, blank=True, on_delete=models.SET_NULL, related_name="photos")
    nas_file = models.CharField(max_length=300, blank=True)
    nas_item_id = models.BigIntegerField(null=True, blank=True)
    nas_in_album = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "external_id"], condition=models.Q(external_id__isnull=False),
                                               name="uq_photo_source_external")]
        indexes = [models.Index(fields=["group", "-taken_at"], name="ix_photo_group_taken"),
                   models.Index(fields=["group", "-added_at"], name="ix_photo_group_added")]

    def __str__(self):
        return self.filename


class Book(models.Model):
    """포토북: '2026년 10월 베스트 뽑아줘' 한 번의 결과. 사진을 빼고 넣고 순서를 바꿀 수 있다."""
    PENDING, RUNNING, DONE, FAILED = "pending", "running", "done", "failed"
    STATUSES = [(PENDING, "기다림"), (RUNNING, "고르는 중"), (DONE, "완성"), (FAILED, "실패")]

    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="books")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="books")
    title = models.CharField(max_length=80)
    prompt = models.CharField(max_length=300)
    sources = models.ManyToManyField(Source, blank=True, related_name="+")
    # AI 가 프롬프트에서 읽은 조건 {start, end, count, theme}
    criteria = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    progress = models.CharField(max_length=80, blank=True)
    error = models.CharField(max_length=300, blank=True)
    summary = models.TextField(blank=True)
    model = models.CharField(max_length=80, blank=True)
    auto = models.BooleanField(default=False)  # 매주 자동으로 만든 '이번 주 베스트'
    created_at = models.DateTimeField(auto_now_add=True)
    # 마지막으로 고르기를 시작한 때 (다시 고르기 포함) — 멈춘 일 찾기에 쓴다
    started_at = models.DateTimeField(null=True, blank=True)
    # 맡은 서버가 30초마다 남기는 '아직 하고 있어요' — 끊기면 서버가 내려간 것 (jobs.fail_stale)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    # 내보낸 곳
    nas_album_id = models.BigIntegerField(null=True, blank=True)
    nas_folder = models.CharField(max_length=300, blank=True)
    exported_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["group", "-created_at"], name="ix_book_group_created")]

    def __str__(self):
        return self.title


class BookItem(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="items")
    photo = models.ForeignKey(Photo, on_delete=models.CASCADE, related_name="+")
    position = models.PositiveIntegerField(default=0)
    reason = models.CharField(max_length=300, blank=True)
    is_cover = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["book", "photo"], name="uq_bookitem_book_photo")]


class Export(models.Model):
    """내보내기 한 번: NAS 앨범 만들기 · NAS 폴더에 올리기 · NAS 에 zip 올리기 · 기기로 zip 받기"""
    ALBUM, FOLDER, NAS_ZIP, ZIP = "album", "folder", "nas_zip", "zip"
    KINDS = [(ALBUM, "NAS 앨범"), (FOLDER, "NAS 폴더"), (NAS_ZIP, "NAS 에 zip"), (ZIP, "zip 받기")]

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="exports")
    kind = models.CharField(max_length=10, choices=KINDS)
    status = models.CharField(max_length=10, default=Book.PENDING)
    progress = models.CharField(max_length=80, blank=True)
    error = models.CharField(max_length=300, blank=True)
    result_key = models.CharField(max_length=200, blank=True)  # zip 받기: 버킷의 zip (하루 뒤 지움)
    result = models.JSONField(default=dict, blank=True)
    requested_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
