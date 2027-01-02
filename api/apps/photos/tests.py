import io
import os
import shutil
import tempfile
import zipfile
from datetime import UTC, date, datetime, timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.files import images, storage
from apps.groups.models import Group, Membership
from apps.photos import crypto, curate, jobs, sync
from apps.photos.models import Book, BookItem, Export, Photo, Source
from apps.synology.client import Client, Item, SynologyError, parse_share_link
from apps.synology.models import NasConnection

TMP = tempfile.mkdtemp()


def jpeg(color=(200, 80, 40), size=(640, 480), noise=False) -> bytes:
    img = Image.new("RGB", size, color)
    if noise:  # 선명한 가장자리
        for x in range(0, size[0], 8):
            for y in range(size[1]):
                img.putpixel((x, y), (255, 255, 255))
    out = io.BytesIO()
    img.save(out, "JPEG")
    return out.getvalue()


def run_now(fn, *args):  # 뒤에서 돌리던 일을 테스트에서는 바로
    fn(*args)


class FakeClient:
    """NAS 대신: 사진 n장 (하루에 한 장씩, 2026-10-01 부터)"""

    def __init__(self, n=5):
        self.items = [Item(id=100 + i, filename=f"IMG_{i}.jpg", taken_at=datetime(2026, 10, 1 + i, 3, tzinfo=UTC),
                           width=640, height=480, cache_key=f"ck{i}", type="photo", filesize=1000, exif={}, tags=[],
                           people=[]) for i in range(n)]
        self.albums_made, self.uploads = [], []
        self.sid = "sid"

    def iter_items(self, album_id=None, since=None, **kw):
        return [it for it in sorted(self.items, key=lambda i: i.taken_at, reverse=True)
                if not since or it.taken_at >= since]

    def thumbnail(self, item_id, cache_key, size="xl"):
        i = item_id - 100
        return jpeg((40 * i % 255, 100, 200 - 30 * i % 200), noise=i % 2 == 0)

    def download(self, item_id):
        r = mock.Mock()
        r.content = jpeg()
        return r

    def create_album(self, name, ids):
        self.albums_made.append((name, ids))
        return 77

    def create_folder(self, parent, name):
        return f"{parent}/{name}"

    def upload(self, folder, filename, data, content_type="application/octet-stream"):
        self.uploads.append((folder, filename))

    def check(self):
        return {"ok": True}


@override_settings(STORAGE_BACKEND="local", LOCAL_STORAGE_ROOT=TMP, AI_PROVIDER="none")
class Base(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user("mom", password="pw-123456!")
        self.other = User.objects.create_user("stranger", password="pw-123456!")
        self.group = Group.objects.create(name="우리집", created_by=self.user)
        Membership.objects.create(group=self.group, user=self.user, role=Membership.OWNER)
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self.fake = FakeClient()
        patches = [mock.patch.object(jobs, "submit", side_effect=run_now),
                   mock.patch.object(sync, "client_for", return_value=self.fake),
                   mock.patch.object(NasConnection, "client", return_value=self.fake)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def add_share(self) -> Source:
        r = self.api.post(f"/api/groups/{self.group.id}/sources", {
            "kind": "share", "link": "https://nas.example.com:5001/mo/sharing/AbCdEf123"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return Source.objects.get(id=r.json()["id"])


class PerUnitTest(TestCase):
    today = date(2026, 12, 30)

    def test_reads_per_month_and_total(self):
        r = curate.parse_rules("월 2장씩 총 24장을 뽑아줘. 웃고 흔들리지 않은 사진으로", self.today)
        self.assertEqual((r["per"], r["count"], r.get("sharp")), ({"unit": "month", "n": 2}, 24, True))
        r = curate.parse_rules("올해 달마다 3장", self.today)
        self.assertEqual((r["per"], r.get("count")), ({"unit": "month", "n": 3}, None))
        self.assertEqual(curate.parse_prompt("올해 달마다 3장", self.today)["count"], 36)  # 12달 × 3
        self.assertEqual(curate.parse_rules("주마다 1장씩", self.today)["per"], {"unit": "week", "n": 1})
        self.assertNotIn("per", curate.parse_rules("10월 베스트 30장", self.today))

    def _photos(self, months: dict[int, int]) -> list[Photo]:
        out, pid = [], 0
        for mo, k in months.items():
            for i in range(k):
                pid += 1
                out.append(Photo(id=pid, taken_at=datetime(2026, mo, 1 + i * 3, 12, tzinfo=curate.KST),
                                 dhash=f"{pid * 7919:016x}"[-16:], sharpness=100, ai_score=float(pid % 7), ai_caption=f"사진 {pid}"))
        return out

    def _count_by_month(self, chosen):
        out = {}
        for p, _ in chosen:
            out[p.taken_at.month] = out.get(p.taken_at.month, 0) + 1
        return out

    def test_keeps_n_per_month_without_ai(self):
        pool = self._photos({1: 6, 2: 1, 3: 5})
        chosen, _ = curate.pick(pool, {"count": 24, "per": {"unit": "month", "n": 2}})
        self.assertEqual(self._count_by_month(chosen), {1: 2, 2: 1, 3: 2})

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4")
    def test_ai_picks_are_fitted_per_month(self):
        pool = self._photos({1: 6, 2: 3, 3: 5})
        jan = [p.id for p in pool if p.taken_at.month == 1]
        answer = {"summary": "s", "picks": [{"id": i, "reason": "웃음"} for i in jan[:4]]}  # 1월만 4장
        with mock.patch("apps.ai.openai_compat.chat_json", return_value=answer) as chat:
            chosen, summary = curate.pick(pool, {"count": 24, "per": {"unit": "month", "n": 2}})
        self.assertIn("달마다 2장씩", chat.call_args[0][0])
        self.assertEqual(self._count_by_month(chosen), {1: 2, 2: 2, 3: 2})
        self.assertEqual([p.id for p, _ in chosen if p.taken_at.month == 1], jan[:2])  # AI 가 먼저 고른 것
        chosen, _ = curate.pick(pool, {"count": 4, "per": {"unit": "month", "n": 2}})
        self.assertEqual(len(chosen), 4)  # 총 장 수가 더 적으면 그만큼만


class CryptoTest(TestCase):
    def test_round_trip_and_stored_encrypted(self):
        g = Group.objects.create(name="g")
        nas = NasConnection.objects.create(group=g, base_url="https://nas", account="a", password="s3cret!")
        with connection.cursor() as c:
            c.execute("select password from synology_nasconnection where id=%s", [nas.id])
            raw = c.fetchone()[0]
        self.assertTrue(raw.startswith("enc1:"))
        self.assertNotIn("s3cret", raw)
        self.assertEqual(NasConnection.objects.get(id=nas.id).password, "s3cret!")

    def test_key_rotation_reads_old_values(self):
        from cryptography.fernet import Fernet
        old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
        with override_settings(FIELD_ENCRYPTION_KEYS=[old]):
            crypto._fernet.cache_clear()
            token = crypto.encrypt("x")
        with override_settings(FIELD_ENCRYPTION_KEYS=[new, old]):
            crypto._fernet.cache_clear()
            self.assertEqual(crypto.decrypt(token), "x")
            rotated = crypto.rotate(token)
        with override_settings(FIELD_ENCRYPTION_KEYS=[new]):
            crypto._fernet.cache_clear()
            self.assertEqual(crypto.decrypt(rotated), "x")
        crypto._fernet.cache_clear()

    def test_rotate_keys_keeps_share_link_dedupe(self):
        from cryptography.fernet import Fernet
        from django.core.management import call_command
        old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
        link = "https://nas.example.com/mo/sharing/AbC123"
        base, pp = parse_share_link(link)
        g = Group.objects.create(name="g")
        try:
            with override_settings(FIELD_ENCRYPTION_KEYS=[old]):
                crypto._fernet.cache_clear()
                s = Source.objects.create(group=g, kind="share", link=link, link_index=crypto.blind_index(f"{base}|{pp}"))
            with override_settings(FIELD_ENCRYPTION_KEYS=[new, old]):
                crypto._fernet.cache_clear()
                call_command("rotate_keys", stdout=open(os.devnull, "w"))
            with override_settings(FIELD_ENCRYPTION_KEYS=[new]):  # 옛 키를 뺀 뒤에도
                crypto._fernet.cache_clear()
                s.refresh_from_db()
                self.assertEqual(s.link, link)
                self.assertEqual(s.link_index, crypto.blind_index(f"{base}|{pp}"))
        finally:
            crypto._fernet.cache_clear()


class ParseTest(TestCase):
    today = date(2026, 12, 30)

    def test_rules(self):
        r = curate.parse_rules("2026년 10월 베스트 뽑아줘", self.today)
        self.assertEqual((r["start"], r["end"]), (date(2026, 10, 1), date(2026, 10, 31)))
        r = curate.parse_rules("작년 여름 바다 사진 30장", self.today)
        self.assertEqual((r["start"], r["end"], r["count"]), (date(2025, 6, 1), date(2025, 8, 31), 30))
        r = curate.parse_rules("지난주 베스트", self.today)
        self.assertEqual((r["start"], r["end"]), (date(2026, 12, 21), date(2026, 12, 27)))
        r = curate.parse_rules("12월 24일~25일 크리스마스", self.today)
        self.assertEqual((r["start"], r["end"]), (date(2026, 12, 24), date(2026, 12, 25)))
        r = curate.parse_rules("12월 첫 주 가족 사진 4장", self.today)
        self.assertEqual((r["start"], r["end"], r["count"]), (date(2026, 12, 1), date(2026, 12, 7), 4))
        r = curate.parse_rules("11월 마지막 주", self.today)
        self.assertEqual((r["start"], r["end"]), (date(2026, 11, 24), date(2026, 11, 30)))
        r = curate.parse_rules("올해 겨울", self.today)
        self.assertEqual((r["start"], r["end"]), (date(2026, 12, 1), date(2027, 2, 28)))

    @override_settings(AI_PROVIDER="none")
    def test_without_ai_defaults(self):
        c = curate.parse_prompt("2026년 10월 베스트 뽑아줘", self.today)
        self.assertEqual(c["title"], "2026년 10월 베스트")
        self.assertEqual(c["count"], curate.DEFAULT_COUNT)
        c = curate.parse_prompt("좋은 사진", self.today)  # 날짜가 없으면 기간 없이 (모든 사진)
        self.assertEqual((c["start"], c["end"], c["title"]), (None, None, "우리 가족 베스트"))

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4")
    def test_ai_dates_ignored_without_time_words(self):
        with mock.patch("apps.ai.openai_compat.chat_json", return_value={
                "start": "2026-12-01", "end": "2026-12-30", "theme": "가족", "title": "가족"}):
            c = curate.parse_prompt("가족 사진 베스트", self.today)
            self.assertEqual((c["start"], c["end"]), (None, None))
            c = curate.parse_prompt("방학 때 사진", self.today)  # 때를 가리키는 말이 있으면 AI 날짜를 쓴다
            self.assertEqual(c["start"], "2026-12-01")

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4")
    def test_ai_adds_theme_but_rules_win_dates(self):
        with mock.patch("apps.ai.openai_compat.chat_json", return_value={
                "start": "2026-01-01", "end": "2026-01-31", "count": 5, "theme": "아이가 웃는 사진", "title": "웃음"}):
            c = curate.parse_prompt("10월 아이 웃는 사진 12장", self.today)
        self.assertEqual((c["start"], c["end"], c["count"], c["theme"]), ("2026-10-01", "2026-10-31", 12, "아이가 웃는 사진"))


class ImageTest(TestCase):
    def test_sharpness_and_dhash(self):
        flat = images.process(jpeg())
        sharp = images.process(jpeg(noise=True))
        self.assertGreater(sharp.sharpness, flat.sharpness)
        self.assertEqual(len(flat.dhash), 16)
        self.assertEqual(images.hamming(flat.dhash, images.process(jpeg()).dhash), 0)

    def test_prefilter_drops_burst_duplicates(self):
        t = datetime(2026, 10, 1, tzinfo=UTC)
        burst = [Photo(id=i, taken_at=t + timedelta(seconds=i), dhash="ffff0000ffff0000", sharpness=10 + i) for i in range(5)]
        other = Photo(id=9, taken_at=t + timedelta(hours=2), dhash="0000ffff0000ffff", sharpness=5)
        kept = curate.prefilter(burst + [other], 100)
        self.assertEqual([p.id for p in kept], [4, 9])  # 연속 촬영은 가장 선명한 것 하나만


class ShareLinkTest(TestCase):
    def test_parse(self):
        self.assertEqual(parse_share_link("https://nas.example.com:5001/mo/sharing/AbC_12"),
                         ("https://nas.example.com:5001", "AbC_12"))
        self.assertEqual(parse_share_link("https://home.example.com/photo/mo/sharing/Zz9"), ("https://home.example.com", "Zz9"))
        with self.assertRaises(SynologyError):
            parse_share_link("https://example.com/album/1")

    def test_guest_thumbnail_falls_back_to_sharing_path(self):
        c = Client("https://nas", passphrase="Pp1")
        c._versions, c._share_ready = {}, True
        refused = mock.Mock(status_code=200, headers={"Content-Type": "application/json"},
                            json=mock.Mock(return_value={"success": False, "error": {"code": 105}}))
        image = mock.Mock(status_code=200, headers={"Content-Type": "image/jpeg"}, content=b"jpg")
        with mock.patch.object(c.http, "get", side_effect=[refused, image]) as get:
            self.assertEqual(c.thumbnail(1, "ck"), b"jpg")
        self.assertIn("/mo/sharing/webapi/", get.call_args_list[1].args[0])
        self.assertEqual(get.call_args_list[1].kwargs["params"]["passphrase"], "Pp1")

    def test_thumbnail_falls_back_to_smaller_size(self):
        c = Client("https://nas", "a", "p", sid="s")
        c._versions = {}
        missing = mock.Mock(status_code=404, headers={"Content-Type": "text/html"})
        image = mock.Mock(status_code=200, headers={"Content-Type": "image/jpeg"}, content=b"jpg")
        with mock.patch.object(c.http, "get", side_effect=[missing, image]) as get:
            self.assertEqual(c.thumbnail(1, "ck"), b"jpg")
        self.assertEqual([k.kwargs["params"]["size"] for k in get.call_args_list], ["xl", "m"])
        with mock.patch.object(c.http, "get", side_effect=[missing] * 3), self.assertRaises(SynologyError) as err:
            c.thumbnail(1, "ck")
        self.assertIn("HTTP 404", str(err.exception))  # 코드 0 대신 무슨 답이었는지

    def test_expired_session_uses_session_another_thread_renewed(self):
        c = Client("https://nas", "a", "p", sid="old")
        c._versions = {}
        expired = mock.Mock(status_code=200, headers={"Content-Type": "application/json"},
                            json=mock.Mock(return_value={"success": False, "error": {"code": 119}}))
        image = mock.Mock(status_code=200, headers={"Content-Type": "image/jpeg"}, content=b"jpg")

        def get(url, params, **kw):
            if params["_sid"] == "old":
                c.sid = "new"  # 그사이 다른 스레드가 다시 로그인했다
                return expired
            return image
        with mock.patch.object(c.http, "get", side_effect=get), mock.patch.object(c, "login") as login:
            self.assertEqual(c.thumbnail(1, "ck"), b"jpg")
        login.assert_not_called()

    def test_client_relogins_once_on_expired_session(self):
        c = Client("https://nas", "a", "p", sid="old")
        c._versions = {}
        replies = [{"success": False, "error": {"code": 119}}, {"success": True, "data": {"sid": "new"}},
                   {"success": True, "data": {"list": []}}]
        resp = [mock.Mock(json=mock.Mock(return_value=r), status_code=200) for r in replies]
        with mock.patch.object(c.http, "get", side_effect=[resp[0], resp[2]]), \
                mock.patch.object(c.http, "post", side_effect=[resp[1]]):
            self.assertEqual(c.list_items(), [])
        self.assertEqual(c.sid, "new")


class SyncFixTest(Base):
    def test_share_imports_old_photos(self):
        for i, it in enumerate(self.fake.items):  # 몇 년 전 사진만 있는 공유 앨범
            it.taken_at = datetime(2019, 5, 1 + i, tzinfo=UTC)
        src = self.add_share()
        r = self.api.get(f"/api/groups/{self.group.id}/photos").json()
        self.assertEqual(len(r["items"]), 5)
        self.assertEqual(self.api.get(f"/api/groups/{self.group.id}/sources").json()[0]["photo_count"], 5)
        self.assertEqual(Source.objects.get(id=src.id).sync_error, "")

    def test_share_fills_photos_older_than_last_sync(self):
        src = self.add_share()  # 2026-10 사진 5장
        self.fake.items += [Item(id=900 + i, filename=f"OLD_{i}.jpg", taken_at=datetime(2021, 3, 1 + i, tzinfo=UTC),
                                 width=640, height=480, cache_key=f"old{i}", type="photo", filesize=1, exif={}, tags=[],
                                 people=[]) for i in range(3)]
        self.assertEqual(sync.sync(src.id), 3)
        self.assertEqual(Photo.objects.filter(source=src).exclude(key="").count(), 8)
        self.assertEqual(sync.sync(src.id), 0)  # 다시 돌려도 겹치지 않는다

    def test_failed_thumbnails_are_reported_and_retried(self):
        good = self.fake.thumbnail
        self.fake.thumbnail = mock.Mock(side_effect=SynologyError("NAS 가 요청을 거절했어요 (코드 105)."))
        src = self.add_share()
        s = self.api.get(f"/api/groups/{self.group.id}/sources").json()[0]
        self.assertEqual(s["photo_count"], 0)  # 사진 화면에 안 보이는 것은 세지 않는다
        self.assertEqual(s["sync_status"], "failed")
        self.assertIn("5장의 미리보기", s["sync_error"])
        self.assertIn("105", s["sync_error"])
        # NAS 가 고쳐지면 다음 가져오기에서 다시 받는다
        self.fake.thumbnail = good
        self.assertEqual(sync.sync(src.id), 5)
        self.assertEqual(len(self.api.get(f"/api/groups/{self.group.id}/photos").json()["items"]), 5)
        self.assertEqual(Source.objects.get(id=src.id).sync_error, "")


class StorageErrorTest(Base):
    def _bad_key(self):
        from botocore.exceptions import ClientError
        err = ClientError({"Error": {"Code": "InvalidAccessKeyId", "Message": "no"}}, "PutObject")
        client = mock.Mock(put_object=mock.Mock(side_effect=err))
        return [override_settings(STORAGE_BACKEND="s3", S3_BUCKET="b"),
                mock.patch.object(storage, "_client", return_value=client)]

    def test_sync_reports_bad_s3_key(self):
        ctx = self._bad_key()
        for c in ctx:
            c.__enter__()
        try:
            src = self.add_share()
        finally:
            for c in reversed(ctx):
                c.__exit__(None, None, None)
        src.refresh_from_db()
        self.assertEqual(src.sync_status, "failed")
        self.assertIn("S3_ACCESS_KEY_ID", src.sync_error)

    def test_upload_returns_503_with_reason(self):
        ctx = self._bad_key()
        for c in ctx:
            c.__enter__()
        try:
            f = io.BytesIO(jpeg())
            f.name = "a.jpg"
            r = self.api.post(f"/api/groups/{self.group.id}/photos", {"files": [f]}, format="multipart")
        finally:
            for c in reversed(ctx):
                c.__exit__(None, None, None)
        self.assertEqual(r.status_code, 503)
        self.assertIn("InvalidAccessKeyId", r.json()["detail"])


class FlowTest(Base):
    def test_share_sync_book_and_zip(self):
        src = self.add_share()
        self.assertEqual(Photo.objects.filter(source=src).count(), 5)
        self.assertTrue(all(p.key and p.dhash for p in Photo.objects.all()))
        # 공유 링크는 DB 에 암호화돼 있고, 응답에는 호스트만
        with connection.cursor() as c:
            c.execute("select link from photos_source where id=%s", [src.id])
            self.assertNotIn("AbCdEf123", c.fetchone()[0])
        self.assertEqual(self.api.get(f"/api/groups/{self.group.id}/sources").json()[0]["host"], "nas.example.com:5001")
        # 같은 링크 두 번은 안 된다
        r = self.api.post(f"/api/groups/{self.group.id}/sources", {
            "kind": "share", "link": "https://nas.example.com:5001/mo/sharing/AbCdEf123"}, format="json")
        self.assertEqual(r.status_code, 400)

        home = self.api.get(f"/api/groups/{self.group.id}/home").json()
        self.assertEqual(home["new_count"], 5)
        self.api.post(f"/api/groups/{self.group.id}/home/seen")
        self.assertEqual(self.api.get(f"/api/groups/{self.group.id}/home").json()["new_count"], 0)

        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 베스트 3장 뽑아줘"}, format="json")
        self.assertEqual(r.status_code, 201)
        book = self.api.get(f"/api/books/{r.json()['id']}").json()
        self.assertEqual(book["status"], "done", book)
        self.assertEqual(book["title"], "2026년 10월 베스트")
        self.assertEqual(len(book["items"]), 3)
        self.assertEqual(sum(i["is_cover"] for i in book["items"]), 1)
        times = [i["taken_at"] for i in book["items"]]
        self.assertEqual(times, sorted(times))  # 찍은 순서대로

        # 순서 바꾸고 하나 빼기
        ids = [i["id"] for i in book["items"]]
        r = self.api.put(f"/api/books/{book['id']}/items",
                         {"items": [{"photo_id": ids[2]}, {"photo_id": ids[0]}], "cover_id": ids[0]}, format="json")
        self.assertEqual([i["id"] for i in r.json()["items"]], [ids[2], ids[0]])

        r = self.api.post(f"/api/books/{book['id']}/exports", {"kind": "zip"}, format="json")
        ex = self.api.get(f"/api/exports/{r.json()['id']}").json()
        self.assertEqual(ex["status"], "done", ex)
        key = Export.objects.get(id=ex["id"]).result_key
        with zipfile.ZipFile(io.BytesIO(storage.get_bytes(key))) as zf:
            self.assertEqual(len(zf.namelist()), 2)
        dl = self.api.get(ex["download_url"])
        self.assertEqual(dl.status_code, 200)
        self.assertIn("attachment", dl["Content-Disposition"])

        # NAS 없이 NAS 로 내보내기는 안 된다
        self.assertEqual(self.api.post(f"/api/books/{book['id']}/exports", {"kind": "album"}, format="json").status_code, 400)

    def test_empty_period_fails_politely(self):
        self.add_share()
        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2020년 1월 베스트"}, format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.FAILED)
        self.assertIn("사진이 없어요", book.error)
        self.assertIn("2026.10.01 ~ 2026.10.05", book.error)  # 사진이 있는 때를 알려 준다

    def test_picked_period_wins_and_survives_retry(self):
        self.add_share()  # 2026-10-01 ~ 10-05
        r = self.api.post(f"/api/groups/{self.group.id}/books",
                          {"prompt": "2020년 1월 베스트", "start": "2026-10-02", "end": "2026-10-03"}, format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.DONE, book.error)
        self.assertEqual((book.criteria["start"], book.criteria["end"]), ("2026-10-02", "2026-10-03"))
        self.assertEqual(book.items.count(), 2)
        # 부탁을 고쳐 다시 골라도 고른 기간은 그대로
        self.api.post(f"/api/books/{book.id}/retry", {"prompt": "아이 사진"}, format="json")
        book.refresh_from_db()
        self.assertEqual((book.criteria["start"], book.criteria["end"]), ("2026-10-02", "2026-10-03"))

    def test_only_uploaded_photos_are_deletable(self):
        src = self.add_share()
        pid = Photo.objects.filter(source=src).first().id
        self.assertFalse(self.api.get(f"/api/photos/{pid}").json()["deletable"])
        self.assertEqual(self.api.delete(f"/api/photos/{pid}").status_code, 400)  # NAS 사진은 지우지 않는다
        self.assertTrue(Photo.objects.filter(id=pid).exists())

    def test_period_only_without_prompt(self):
        self.add_share()
        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "", "start": "2026-10-01"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.DONE, book.error)
        self.assertEqual(book.title, "2026.10.1 부터 베스트")
        bad = self.api.post(f"/api/groups/{self.group.id}/books", {"start": "2026-10-05", "end": "2026-10-01"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.api.post(f"/api/groups/{self.group.id}/books", {}, format="json").status_code, 400)

    def test_no_date_uses_all_photos(self):
        for i, it in enumerate(self.fake.items):  # 몇 년 전 사진만
            it.taken_at = datetime(2019, 5, 1 + i, tzinfo=UTC)
        self.add_share()
        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "가족 베스트 3장"}, format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.DONE, book.error)
        self.assertEqual(book.items.count(), 3)

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4",
                       AI_BATCH_SIZE=2)
    def test_ai_scores_once_and_picks(self):
        self.add_share()
        calls = []

        def fake_chat(system, content, **kw):
            calls.append(system[:10])
            if isinstance(content, list):
                n = sum(1 for c in content if c["type"] == "image_url")
                return {"photos": [{"index": i + 1, "score": 5 + i, "caption": f"장면 {i}"} for i in range(n)]}
            if "후보" in system:
                first = Photo.objects.order_by("-ai_score").first()
                return {"summary": "가을 한 달", "picks": [{"id": first.id, "reason": "가장 밝은 웃음"}]}
            return {"theme": "", "title": "10월"}

        with mock.patch("apps.ai.openai_compat.chat_json", side_effect=fake_chat):
            r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 베스트 2장"}, format="json")
            book = Book.objects.get(id=r.json()["id"])
            self.assertEqual(book.status, Book.DONE, book.error)
            self.assertEqual(book.summary, "가을 한 달")
            self.assertEqual(book.items.count(), 2)
            scored = len(calls)
            self.api.post(f"/api/books/{book.id}/retry")
            # 다시 해도 이미 읽은 조건·매긴 점수는 그대로 — 고르기 한 번만
            self.assertEqual(len(calls) - scored, 1)
        self.assertFalse(Photo.objects.filter(ai_score__isnull=True).exists())

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4",
                       AI_BATCH_SIZE=2, AI_CONCURRENCY=2)
    def test_slow_batch_is_skipped_and_tokens_capped(self):
        from apps import ai as ai_mod
        self.add_share()  # 5장 → 묶음 3개
        seen_kw, photo_kw, stuck = [], [], {"left": 1}

        def fake_chat(system, content, **kw):
            seen_kw.append(kw)
            if isinstance(content, list):
                photo_kw.append(kw)
                n = sum(1 for c in content if c["type"] == "image_url")
                if stuck["left"] and n == 2 and len([k for k in seen_kw if k.get("timeout")]) == 2:
                    stuck["left"] = 0
                    raise ai_mod.AIError("로컬 AI 가 너무 오래 걸려요.")  # 두 번째 묶음이 시간 초과
                return {"photos": [{"index": i + 1, "score": 6, "caption": "장면"} for i in range(n)]}
            if "후보" in system:
                return {"summary": "", "picks": []}
            return {"theme": "", "title": "10월"}

        with mock.patch("apps.ai.openai_compat.chat_json", side_effect=fake_chat):
            r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 베스트 2장"}, format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.DONE, book.error)  # 한 묶음이 막혀도 나머지로 끝난다
        self.assertEqual(Photo.objects.filter(ai_score__isnull=True).count(), 2)  # 건너뛴 묶음만 점수 없음
        self.assertTrue(all(k.get("max_tokens") for k in seen_kw))  # 모든 부름에 답 길이 상한
        self.assertTrue(all(k.get("timeout") for k in photo_kw))  # 사진 묶음은 기다림 상한도

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4",
                       AI_BATCH_SIZE=4, AI_CONCURRENCY=1)
    def test_unreadable_score_answer_is_split_and_retried(self):
        from apps import ai as ai_mod
        self.add_share()  # 5장 → 4·1 묶음
        sizes = []

        def fake_chat(system, content, **kw):
            if isinstance(content, list):
                n = sum(1 for c in content if c["type"] == "image_url")
                sizes.append(n)
                if n > 1:
                    raise ai_mod.AIBadAnswer("AI 답을 읽지 못했어요.")  # 여러 장이면 잘려서 못 읽는다
                return {"photos": [{"index": 1, "score": 7, "caption": "웃는 얼굴"}]}
            if "후보" in system:
                return {"summary": "", "picks": []}
            return {"theme": "웃는 얼굴", "title": "10월"}

        with mock.patch("apps.ai.openai_compat.chat_json", side_effect=fake_chat):
            r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 웃는 얼굴 2장"}, format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.DONE, book.error)
        self.assertFalse(Photo.objects.filter(ai_score__isnull=True).exists())  # 나눠 물어 다 받았다
        self.assertIn(2, sizes)

    @override_settings(AI_PROVIDER="openai_compat", OPENAI_COMPAT_BASE_URL="http://x", OPENAI_COMPAT_MODEL="gemma4",
                       AI_BATCH_SIZE=4, AI_CONCURRENCY=1)
    def test_model_that_never_answers_photos_fails_with_reason(self):
        from apps import ai as ai_mod
        self.add_share()

        def fake_chat(system, content, **kw):
            if isinstance(content, list):
                raise ai_mod.AIBadAnswer("AI 답을 읽지 못했어요.")
            return {"theme": "", "title": "10월"}

        with mock.patch("apps.ai.openai_compat.chat_json", side_effect=fake_chat):
            r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 베스트 2장"}, format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.FAILED)
        self.assertIn("사진을 볼 수 있는 모델", book.error)

    def test_counts_nas_photos_and_skipped_videos(self):
        self.fake.items.append(Item(id=900, filename="MOV.mp4", taken_at=datetime(2026, 10, 9, tzinfo=UTC), width=1, height=1,
                                    cache_key="v", type="video", filesize=1, exif={}, tags=[], people=[]))
        self.add_share()
        s = self.api.get(f"/api/groups/{self.group.id}/sources").json()[0]
        self.assertEqual((s["photo_count"], s["remote_count"], s["video_count"]), (5, 5, 1))

    def test_cut_off_job_is_reported(self):
        self.add_share()
        old = timezone.now() - timedelta(minutes=5)
        cut = Book.objects.create(group=self.group, prompt="x", status=Book.RUNNING, progress="사진 보는 중 3/9",
                                  started_at=old, heartbeat_at=old)
        alive = Book.objects.create(group=self.group, prompt="y", status=Book.RUNNING, started_at=old,
                                    heartbeat_at=timezone.now())
        jobs._own(Book, alive.id)  # 이 프로세스가 맡은 일은 표시가 계속 새로 남는다
        jobs.beat()
        jobs.fail_stale(force=True)
        cut.refresh_from_db()
        alive.refresh_from_db()
        self.assertEqual((cut.status, cut.error, cut.progress), (Book.FAILED, jobs.CUT_OFF, ""))
        self.assertEqual(alive.status, Book.RUNNING)
        jobs._owned[Book].discard(alive.id)
        # 다시 고르면 다시 돈다
        r = self.api.post(f"/api/books/{cut.id}/retry")
        self.assertEqual(r.status_code, 202)
        cut.refresh_from_db()
        self.assertNotEqual(cut.status, Book.FAILED)

    def test_truncated_answer_is_salvaged(self):
        from apps.ai import openai_compat
        cut = '{"photos": [{"index": 1, "score": 7, "caption": "웃는 아이"}, {"index": 2, "score": 5, "caption": "공원"}, {"index": 3, "sco'
        self.assertEqual([r["index"] for r in openai_compat.salvage(cut)["photos"]], [1, 2])
        cut = '<think>사진을 보면</think>{"summary": "가을 \\"한\\" 달", "picks": [{"id": 4, "reason": "밝음"}, {"id": 9, "rea'
        data = openai_compat.salvage(cut)
        self.assertEqual((data["summary"], [r["id"] for r in data["picks"]]), ('가을 "한" 달', [4]))
        self.assertIsNone(openai_compat.salvage("모르겠어요"))

    def test_pool_size_scales_with_count(self):
        self.assertEqual(curate.pool_size(24), 72)
        self.assertEqual(curate.pool_size(4), 36)
        self.assertEqual(curate.pool_size(200), 240)

    def test_nas_connect_album_export_and_permissions(self):
        r = self.api.put(f"/api/groups/{self.group.id}/nas", {
            "base_url": "https://nas.example.com:5001/", "account": "photobook", "password": "pw"}, format="json")
        self.assertEqual(r.status_code, 400)  # 실제 NAS 에 닿지 않음
        with mock.patch("apps.synology.client.Client.check", return_value={}):
            r = self.api.put(f"/api/groups/{self.group.id}/nas", {
                "base_url": "https://nas.example.com:5001/", "account": "photobook", "password": "pw"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn("password", r.json()["nas"])
        lib = self.api.post(f"/api/groups/{self.group.id}/sources", {"kind": "library"}, format="json")
        self.assertEqual(lib.status_code, 201)
        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 2장"}, format="json")
        book_id = r.json()["id"]
        # 하나는 보정본 → 앨범 대신 폴더로 올라간다
        edited = BookItem.objects.filter(book_id=book_id).first().photo
        self.api.put(f"/api/photos/{edited.id}/edit", {"image": io.BytesIO(jpeg()), "edit": '{"brightness": 10}'},
                     format="multipart")
        r = self.api.post(f"/api/books/{book_id}/exports", {"kind": "album"}, format="json")
        ex = Export.objects.get(id=r.json()["id"])
        self.assertEqual(ex.status, Book.DONE, ex.error)
        self.assertEqual(ex.result["in_album"], 1)
        self.assertEqual(ex.result["uploaded"], 1)
        self.assertEqual(Book.objects.get(id=book_id).nas_album_id, 77)
        # 남의 그룹은 안 보인다
        stranger = APIClient()
        stranger.force_authenticate(self.other)
        self.assertEqual(stranger.get(f"/api/books/{book_id}").status_code, 404)
        self.assertEqual(stranger.get(f"/api/photos/{edited.id}/original").status_code, 404)
        self.assertEqual(stranger.get(f"/api/groups/{self.group.id}/nas").status_code, 404)

    def test_upload_edit_revert(self):
        f = io.BytesIO(jpeg())
        f.name = "a.jpg"
        r = self.api.post(f"/api/groups/{self.group.id}/photos", {"files": [f]}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        pid = r.json()["items"][0]["id"]
        r = self.api.put(f"/api/photos/{pid}/edit", {"image": io.BytesIO(jpeg((10, 10, 10))), "edit": '{"contrast": 5}'},
                         format="multipart")
        self.assertTrue(r.json()["edited"])
        self.assertEqual(r.json()["edit"], {"contrast": 5})
        r = self.api.delete(f"/api/photos/{pid}/edit")
        self.assertFalse(r.json()["edited"])
        self.assertEqual(self.api.get(f"/api/photos/{pid}/original").status_code, 200)
        self.assertEqual(self.api.delete(f"/api/photos/{pid}").status_code, 204)

    def test_cover_link(self):
        self.add_share()
        self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 2장"}, format="json")
        url = self.api.post(f"/api/groups/{self.group.id}/cover-link").json()["url"]
        anon = APIClient()
        r = anon.get(url.split("testserver")[-1])
        self.assertEqual(r.status_code, 302)
        self.assertTrue(anon.get(r["Location"]).status_code == 200)
        self.api.delete(f"/api/groups/{self.group.id}/cover-link")
        self.assertEqual(anon.get(url.split("testserver")[-1]).status_code, 404)

    def test_weekly_best_once_per_week(self):
        src = self.add_share()
        Source.objects.filter(id=src.id).update(weekly_best=True)
        now = datetime(2026, 10, 5, 1, tzinfo=UTC)  # 월요일 → 지난주 9/28~10/4
        self.assertEqual(len(jobs.weekly_best(now)), 1)
        self.assertEqual(jobs.weekly_best(now), [])

    def test_list_queries_do_not_grow_with_rows(self):
        self.add_share()
        self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 2장"}, format="json")
        with CaptureQueriesContext(connection) as small_books:
            self.api.get(f"/api/groups/{self.group.id}/books")
        with CaptureQueriesContext(connection) as small_home:
            self.api.get(f"/api/groups/{self.group.id}/home")
        for _ in range(4):
            self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 2장"}, format="json")
        with CaptureQueriesContext(connection) as big_books:
            self.api.get(f"/api/groups/{self.group.id}/books")
        with CaptureQueriesContext(connection) as big_home:
            self.api.get(f"/api/groups/{self.group.id}/home")
        self.assertEqual(len(big_books), len(small_books))
        self.assertEqual(len(big_home), len(small_home))
