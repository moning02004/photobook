"""바깥 DB·버킷·AI·NAS·암호화 키 확인: python manage.py check_external"""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from apps import ai
from apps.files import storage
from apps.photos import crypto
from apps.synology.client import SynologyError
from apps.synology.models import NasConnection


class Command(BaseCommand):
    help = "바깥 PostgreSQL·S3 버킷·로컬 AI(gemma4)·그룹 NAS 에 닿는지, 암호화 키가 맞는지 확인한다"

    def line(self, ok: bool | None, label: str, text: str):
        style = self.style.SUCCESS if ok else self.style.WARNING if ok is None else self.style.ERROR
        self.stdout.write(style(f"{label:<6}{'✓' if ok else '-' if ok is None else '✗'} {text}"))

    def handle(self, *args, **options):
        ok = True
        try:
            with connection.cursor() as c:
                c.execute("select 1")
            self.line(True, "DB", f"{connection.vendor} {connection.settings_dict.get('HOST', '')}")
        except Exception as e:
            ok = False
            self.line(False, "DB", str(e))
        try:
            self.line(True, "파일", storage.check())
        except Exception as e:
            ok = False
            self.line(False, "파일", str(e))
        try:
            assert crypto.decrypt(crypto.encrypt("check")) == "check"
            self.line(True if settings.FIELD_ENCRYPTION_KEYS else None, "암호화",
                      f"키 {len(settings.FIELD_ENCRYPTION_KEYS)}개" if settings.FIELD_ENCRYPTION_KEYS
                      else "FIELD_ENCRYPTION_KEYS 없음 — SECRET_KEY 에서 만든 개발용 키")
        except Exception as e:
            ok = False
            self.line(False, "암호화", str(e))
        if ai.enabled():
            try:
                self.line(True, "AI", ai.check())
            except ai.AIError as e:
                ok = False
                self.line(False, "AI", str(e))
        else:
            self.line(None, "AI", "꺼짐 (AI_PROVIDER=none, 선명도 순으로만 고른다)")
        for nas in NasConnection.objects.select_related("group"):
            try:
                nas.client().check()
                self.line(True, "NAS", f"{nas.group.name}: {nas.account}@{nas.base_url}")
            except (SynologyError, ValueError) as e:
                ok = False
                self.line(False, "NAS", f"{nas.group.name}: {e}")
        if not ok:
            raise SystemExit(1)
