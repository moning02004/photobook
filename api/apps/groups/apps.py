from django.apps import AppConfig


class GroupsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.groups"
    label = "family_groups"  # django.contrib.auth 의 Group 과 이름이 겹치지 않게
    verbose_name = "그룹"
