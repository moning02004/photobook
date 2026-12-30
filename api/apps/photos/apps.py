from django.apps import AppConfig


class PhotosConfig(AppConfig):
    name = "apps.photos"
    verbose_name = "사진·포토북"

    def ready(self):
        from apps.photos import signals  # noqa: F401
