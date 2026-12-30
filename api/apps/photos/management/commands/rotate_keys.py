"""암호화 키 바꾸기: FIELD_ENCRYPTION_KEYS 맨 앞에 새 키를 넣고 이 명령으로 다시 쓴 뒤, 옛 키를 뺀다."""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.photos import crypto
from apps.photos.models import Source
from apps.synology.client import parse_share_link
from apps.synology.models import NasConnection


class Command(BaseCommand):
    help = "암호화한 값(NAS 비밀번호·세션·공유 링크)을 첫 키로 다시 암호화한다"

    @transaction.atomic
    def handle(self, *args, **options):
        n = 0
        for nas in NasConnection.objects.all():
            nas.save(update_fields=["password", "session"])  # 읽을 때 풀고(모든 키), 쓸 때 첫 키로
            n += 1
        for s in Source.objects.exclude(link=""):
            base, passphrase = parse_share_link(s.link)
            s.link_index = crypto.blind_index(f"{base}|{passphrase}")
            s.save(update_fields=["link", "link_index"])
            n += 1
        self.stdout.write(self.style.SUCCESS(f"{n}개를 다시 암호화했어요."))
