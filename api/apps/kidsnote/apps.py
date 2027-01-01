from django.apps import AppConfig


class KidsnoteConfig(AppConfig):
    name = "apps.kidsnote"
    verbose_name = "키즈노트 연결"

    def ready(self):
        from apps.kidsnote import worker
        worker.start()
