"""행이 지워지면 버킷의 파일도 지운다 (그룹·출처를 지우면 CASCADE 로 사진이 같이 지워진다)."""
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.files import storage
from apps.photos.models import Export, Photo


def _later(keys: list[str]) -> None:
    keys = [k for k in keys if k]
    if keys:
        transaction.on_commit(lambda: [storage.delete(k) for k in keys])


@receiver(post_delete, sender=Photo)
def photo_files(sender, instance: Photo, **kwargs):
    _later([instance.key, instance.thumb_key, instance.original_key, instance.edited_key])


@receiver(post_delete, sender=Export)
def export_files(sender, instance: Export, **kwargs):
    _later([instance.result_key])
