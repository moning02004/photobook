from django.contrib import admin

from apps.photos.models import Book, Photo, Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "group", "synced_at", "sync_status")
    exclude = ("link",)  # 공유 링크는 관리자 화면에도 보이지 않게


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ("filename", "group", "taken_at", "ai_score")
    list_select_related = ("group",)


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "group", "status", "created_at")
    list_select_related = ("group",)
