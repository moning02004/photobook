# 키즈노트 사진을 NAS 에 찍은 날짜로 다시 올린다 (전에는 올린 날로 보였다).
# 같은 이름으로 덮어쓰고, 다음 확인·수집 때 앨범에 다시 넣는다.
from django.db import migrations


def redo(apps, schema_editor):
    Photo = apps.get_model("photos", "Photo")
    Photo.objects.filter(source__kind="kidsnote").exclude(nas_file="").update(nas_file="", nas_item_id=None, nas_in_album=False)


class Migration(migrations.Migration):
    dependencies = [("photos", "0004_kidsnote_notes")]
    operations = [migrations.RunPython(redo, migrations.RunPython.noop)]
