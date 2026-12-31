"""주기 작업: python manage.py tick (쿠버네티스 CronJob · compose scheduler 가 15분마다)

- 확인할 때가 된 출처에서 새 사진 가져오기 (SYNC_INTERVAL_MINUTES)
- 월요일이면 지난주 '주간 베스트' 만들기 (weekly_best 를 켠 출처)
- 멈춘 일 정리, 하루 지난 zip 지우기
"""
from django.core.management.base import BaseCommand

from apps.photos import jobs, sync


class Command(BaseCommand):
    help = "새 사진 확인 · 주간 베스트 · 정리"

    def handle(self, *args, **options):
        jobs.fail_stale()
        total = 0
        for sid in sync.due_sources().values_list("id", flat=True):
            total += sync.sync(sid)
        from apps.kidsnote import nas as kidsnote_nas
        kidsnote_nas.link_pending()  # 키즈노트 사진 중 NAS 앨범에 아직 못 넣은 것
        made = jobs.weekly_best()
        removed = jobs.cleanup_exports()
        self.stdout.write(f"새 사진 {total}장 · 주간 베스트 {len(made)}개 · zip 정리 {removed}개")
