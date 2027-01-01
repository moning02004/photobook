from datetime import date
from unittest import mock

from django.test import TestCase, override_settings

from apps.kidsnote import client as kn
from apps.kidsnote import worker
from apps.kidsnote.client import Child, Client, Entry, KidsnoteError, Media, parse_entry
from apps.kidsnote.models import KidsnoteAccount
from apps.photos import sync
from apps.photos.models import Book, Note, Photo, Source
from apps.photos.tests import Base, jpeg
from apps.synology.client import Item
from apps.synology.models import NasConnection


class FakeKidsnote:
    """키즈노트 대신: 알림장 3편(사진 2·1·0장), 앨범 1편(사진 2장, 그중 1장은 알림장과 같은 사진)"""

    def __init__(self):
        self.downloads = []
        self.reports_data = [
            Entry("report", 11, date(2026, 10, 3), "", "오늘 친구와 블록 놀이를 하며 많이 웃었어요.", "해님반 선생님", "a",
                  [Media(501, "https://img.kidsnote.com/a.jpg", "a.jpg"), Media(502, "https://img.kidsnote.com/b.jpg", "b.jpg")]),
            Entry("report", 12, date(2026, 10, 2), "", "낮잠을 푹 잤어요.", "해님반 선생님", "a",
                  [Media(503, "https://img.kidsnote.com/c.jpg", "c.jpg")]),
            Entry("report", 13, date(2026, 10, 1), "", "사진 없는 날", "해님반 선생님", "a", []),
        ]
        self.albums_data = [
            Entry("album", 21, date(2026, 10, 5), "가을 소풍", "공원에 다녀왔어요.", "해님반", "a",
                  [Media(601, "https://img.kidsnote.com/d.jpg", "d.jpg"), Media(501, "https://img.kidsnote.com/a.jpg", "a.jpg")]),
        ]

    def children(self):
        return [Child(id=7, name="민준", center="햇살어린이집", class_name="해님반", enrollment=70)]

    def reports(self, child):
        return iter(self.reports_data)

    def albums(self, child):
        return iter(self.albums_data)

    def download(self, url):
        self.downloads.append(url)
        return jpeg((len(self.downloads) * 40 % 255, 120, 90), noise=True)

    def check(self):
        return {}


class ParseTest(TestCase):
    def test_report_fields(self):
        e = parse_entry("report", {"id": 9, "date_written": "2026-10-03", "content": "잘 놀았어요", "author_name": "선생님",
                                   "attached_images": [{"id": 1, "original": "https://img.kidsnote.com/o.jpg",
                                                        "small": "https://img.kidsnote.com/s.jpg"}],
                                   "modified": "2026-10-03T10:00:00Z", "num_comments": 2})
        self.assertEqual((e.date, e.content, e.author, e.images[0].url), (date(2026, 10, 3), "잘 놀았어요", "선생님",
                                                                           "https://img.kidsnote.com/o.jpg"))
        self.assertIn("|2", e.modified)
        e = parse_entry("album", {"id": 3, "created": "2026-10-05T01:00:00+09:00", "title": "소풍",
                                  "attached_images": [{"large_resize": "https://img.kidsnote.com/l.jpg"}]})
        self.assertEqual((e.date, e.title, e.images[0].url), (date(2026, 10, 5), "소풍", "https://img.kidsnote.com/l.jpg"))
        self.assertIsNone(parse_entry("report", {"id": 1}))  # 날짜 없음

    def test_pages_follow_next(self):
        c = Client("u", "p", session="s", pause=0)
        pages = [{"results": [{"id": 1, "date_written": "2026-10-03"}],
                  "next": "https://www.kidsnote.com/api/v1_2/children/7/reports/?page=2&page_size=50"},
                 {"results": [{"id": 2, "date_written": "2026-10-02"}], "next": None}]
        with mock.patch.object(Client, "get", side_effect=pages) as get:
            got = [e.id for e in c.reports(Child(id=7, name="민준", enrollment=70))]
        self.assertEqual(got, [1, 2])
        self.assertEqual(get.call_args_list[0].args[2], {"X-ENROLLMENT": "70"})
        self.assertIn("page=2", get.call_args_list[1].args[0])

    def test_login_errors_and_session(self):
        c = Client("Mom ", "pw", pause=0)
        bad = mock.Mock(status_code=400, json=mock.Mock(return_value={"detail": "x"}))
        with mock.patch.object(c, "_request", return_value=bad), self.assertRaises(KidsnoteError) as err:
            c.login()
        self.assertIn("비밀번호가 맞지 않아요", str(err.exception))
        saved = []
        c.on_session = saved.append

        def ok(method, url, **kw):
            self.assertEqual(kw["json"]["username"], "mom")
            c.http.cookies.set("sessionid", "abc", domain="www.kidsnote.com")
            return mock.Mock(status_code=200, json=mock.Mock(return_value={}))
        with mock.patch.object(c, "_request", side_effect=ok):
            self.assertEqual(c.login(), "abc")
        self.assertEqual(saved, ["abc"])

    def test_download_refuses_inside_addresses_only(self):
        c = Client("u", "p", pause=0)
        for url in ("http://127.0.0.1/a.jpg", "http://localhost/a.jpg", "http://192.168.0.2/a.jpg", "file:///etc/passwd"):
            with self.assertRaises(KidsnoteError):
                c.download(url)
        ok = mock.Mock(status_code=200, content=b"jpg")
        public = [(2, 1, 6, "", ("13.124.1.1", 443))]
        with mock.patch("apps.kidsnote.client.socket.getaddrinfo", return_value=public), \
                mock.patch.object(c, "_request", return_value=ok):
            self.assertEqual(c.download("https://kidsnote-photos.example-cdn.com/x.jpg"), b"jpg")  # 키즈노트가 준 다른 저장소
        moved = mock.Mock(status_code=302, headers={"Location": "http://10.0.0.5/secret"})
        with mock.patch("apps.kidsnote.client.socket.getaddrinfo", return_value=public), \
                mock.patch.object(c, "_request", return_value=moved), self.assertRaises(KidsnoteError):
            c.download("https://kidsnote-photos.example-cdn.com/x.jpg")  # 넘겨준 곳이 안쪽이면 거절


class FakeNas:
    """NAS 대신: 올린 파일은 바로 색인된 것으로 친다"""

    def __init__(self, album_exists=False):
        self.files, self.albums, self.added = [], ({"키즈노트": 55} if album_exists else {}), []

    def upload(self, folder, name, data, content_type="application/octet-stream"):
        self.files.append((folder, name))

    def folder_id(self, path):
        return 9 if self.files else None

    def iter_items(self, folder_id=None, **kw):
        return [Item(id=1000 + i, filename=n, taken_at=None, width=1, height=1, cache_key="", type="photo", filesize=1,
                     exif={}, tags=[], people=[]) for i, (_, n) in enumerate(self.files)]

    def find_album(self, name):
        return self.albums.get(name)

    def create_album(self, name, ids):
        self.albums[name] = 77
        self.added += ids
        return 77

    def add_to_album(self, album_id, ids):
        self.added += ids


@override_settings(KIDSNOTE_ENTRY_PAUSE_SECONDS=0)
class FlowTest(Base):
    def setUp(self):
        super().setUp()
        self.kn = FakeKidsnote()
        p = mock.patch.object(KidsnoteAccount, "client", return_value=self.kn)
        p.start()
        self.addCleanup(p.stop)
        self.delays = []

        def later(seconds, fn, *args):  # 예약한 일은 테스트에서 바로
            self.delays.append(seconds)
            fn(*args)
        p2 = mock.patch("apps.photos.jobs.later", side_effect=later)
        p2.start()
        self.addCleanup(p2.stop)

    def connect(self, **extra):
        with mock.patch.object(kn.Client, "login", return_value="sess"), mock.patch.object(kn.Client, "check", return_value={}):
            r = self.api.put(f"/api/groups/{self.group.id}/kidsnote", {"username": "mom", "password": "pw"} | extra, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def add_child(self):
        r = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(worker.run_once(), Photo.objects.filter(source_id=r.json()["id"]).count())  # 전용 일꾼이 가져온다
        return Source.objects.get(id=r.json()["id"])

    def test_connect_add_child_and_import(self):
        data = self.connect()
        self.assertEqual(data["children"][0]["name"], "민준")
        self.assertNotIn("pw", str(data))
        a = KidsnoteAccount.objects.get(group=self.group)
        self.assertEqual((a.username, a.password), ("mom", "pw"))  # 저장은 암호화 (crypto 테스트가 본다)
        src = self.add_child()
        self.assertEqual((src.kind, src.name, src.enrollment_id), (Source.KIDSNOTE, "민준", 70))
        self.assertEqual(Note.objects.filter(source=src).count(), 4)
        self.assertEqual(Photo.objects.filter(source=src).count(), 4)  # 같은 사진(501)은 한 번만
        self.assertEqual(len(self.kn.downloads), 4)
        p = Photo.objects.get(source=src, external_id=503)
        self.assertEqual((p.note.content, p.taken_at.date()), ("낮잠을 푹 잤어요.", date(2026, 10, 2)))
        self.assertTrue(p.original_key)
        src.refresh_from_db()
        self.assertEqual((src.sync_status, src.sync_error), ("idle", ""))
        # 다시 확인: 바뀐 것만 — 새 사진 받지 않음, 고친 글은 본문만 바뀜
        self.kn.reports_data[1].content, self.kn.reports_data[1].modified = "낮잠을 두 시간 잤어요.", "b"
        sync.sync(src.id)
        self.assertEqual(len(self.kn.downloads), 4)
        self.assertEqual(worker.run_once(), 0)  # 방금 했으니 6시간 뒤에
        self.assertEqual(Note.objects.get(source=src, external_id=12).content, "낮잠을 두 시간 잤어요.")

    def test_waits_between_reports_not_between_photos(self):
        self.connect()
        slept = []
        with override_settings(KIDSNOTE_ENTRY_PAUSE_SECONDS=60), mock.patch("apps.kidsnote.sync.clock.sleep", side_effect=slept.append):
            self.add_child()
        # 사진 있는 글 3편(알림장 2 + 앨범 1) → 사이 2번만 쉰다, 한 글 안의 사진끼리는 안 쉰다
        self.assertEqual(len(slept), 2)
        self.assertTrue(all(55 < s <= 60 for s in slept))

    def test_tick_and_books_do_not_run_kidsnote(self):
        from django.core.management import call_command
        self.connect()
        r = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json")
        call_command("tick", stdout=open("/dev/null", "w"))
        self.assertEqual(self.kn.downloads, [])  # tick 은 키즈노트를 건드리지 않는다
        self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "베스트"}, format="json")
        self.assertEqual(self.kn.downloads, [])  # 포토북도 기다리지 않는다
        self.api.post(f"/api/sources/{r.json()['id']}/sync")
        self.assertEqual(self.kn.downloads, [])
        self.assertEqual(list(worker.due().values_list("id", flat=True)), [r.json()["id"]])

    def test_not_admin_cannot_connect(self):
        from apps.groups.models import Membership
        Membership.objects.create(group=self.group, user=self.other)
        self.api.force_authenticate(self.other)
        r = self.api.put(f"/api/groups/{self.group.id}/kidsnote", {"username": "x", "password": "y"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_bad_login_is_reported(self):
        with mock.patch.object(kn.Client, "login", side_effect=KidsnoteError("키즈노트 아이디 또는 비밀번호가 맞지 않아요.")):
            r = self.api.put(f"/api/groups/{self.group.id}/kidsnote", {"username": "mom", "password": "x"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(KidsnoteAccount.objects.exists())

    def test_album_photos_go_to_nas_album_created_once(self):
        NasConnection.objects.create(group=self.group, base_url="https://nas", account="a", password="p")
        nas = FakeNas()
        with mock.patch.object(NasConnection, "client", return_value=nas):
            self.connect()
            src = self.add_child()
        album_photos = Photo.objects.filter(source=src, note__kind=Note.ALBUM)
        self.assertEqual(len(nas.files), album_photos.count())  # 앨범 사진만 (기본)
        self.assertTrue(all(f == "/home/Photos/키즈노트/민준" for f, _ in nas.files))
        self.assertEqual(nas.albums, {"키즈노트": 77})
        self.assertTrue(all(p.nas_in_album and p.nas_item_id for p in album_photos))
        self.assertEqual(KidsnoteAccount.objects.get().nas_album_id, 77)
        self.assertEqual(self.delays[0], 10)  # 올리고 10초 뒤에 앨범에 넣는다
        # 다음 확인에 다시 넣지 않는다
        before = list(nas.added)
        with mock.patch.object(NasConnection, "client", return_value=nas):
            sync.sync(src.id)
        self.assertEqual(nas.added, before)

    def test_unindexed_photos_are_retried_later_and_by_tick(self):
        from django.core.management import call_command
        NasConnection.objects.create(group=self.group, base_url="https://nas", account="a", password="p")
        nas = FakeNas()
        nas.folder_id = lambda path: None  # 아직 색인 전
        with mock.patch.object(NasConnection, "client", return_value=nas):
            self.connect()
            src = self.add_child()
        # 10초마다 서른 번(약 5분) 다시 보고 멈춘다 (테스트는 예약을 바로 돌려 글마다 한 줄씩 생긴다)
        self.assertEqual(set(self.delays), {10})
        self.assertEqual(len(self.delays) % 30, 0)
        self.assertFalse(nas.albums)
        del nas.folder_id  # 이제 색인됨
        with mock.patch.object(NasConnection, "client", return_value=nas), mock.patch("apps.photos.sync.due_sources",
                                                                                     return_value=Source.objects.none()):
            call_command("tick", stdout=open("/dev/null", "w"))
        self.assertEqual(nas.albums, {"키즈노트": 77})
        self.assertFalse(Photo.objects.filter(source=src, nas_in_album=False).exclude(nas_file="").exists())

    def test_one_link_schedule_per_source(self):
        from apps.kidsnote import nas as kn_nas
        calls = []
        with mock.patch("apps.photos.jobs.later", side_effect=lambda *a: calls.append(a)):
            kn_nas.schedule_link(5)
            kn_nas.schedule_link(5)  # 걸려 있으면 또 걸지 않는다
            kn_nas.schedule_link(6)
        self.assertEqual([c[2] for c in calls], [5, 6])
        kn_nas._scheduled.clear()

    def test_existing_nas_album_is_reused_and_all_photos(self):
        NasConnection.objects.create(group=self.group, base_url="https://nas", account="a", password="p")
        nas = FakeNas(album_exists=True)
        with mock.patch.object(NasConnection, "client", return_value=nas):
            self.connect(nas_save="all")
            src = self.add_child()
        self.assertEqual(nas.albums, {"키즈노트": 55})  # 새로 만들지 않음
        self.assertEqual(len(nas.added), Photo.objects.filter(source=src).count())

    @override_settings(AI_PROVIDER="none")
    def test_book_shows_that_days_notes(self):
        self.connect()
        src = self.add_child()
        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "2026년 10월 베스트 3장", "source_ids": [src.id]},
                          format="json")
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.status, Book.DONE, book.error)
        d = self.api.get(f"/api/books/{book.id}").json()
        note_ids = {n["id"] for n in d["notes"]}
        self.assertTrue(note_ids)
        self.assertTrue(all(i.get("note_id") in note_ids for i in d["items"]))
        self.assertTrue(any("웃었어요" in n["content"] or "소풍" in n["title"] or "낮잠" in n["content"] for n in d["notes"]))

    def test_album_export_uses_nas_copy_not_kidsnote_id(self):
        from apps.photos import jobs
        self.connect()
        src = self.add_child()
        p = Photo.objects.filter(source=src).first()
        self.assertIsNone(jobs.nas_item(p))  # NAS 에 아직 없으면 올려서 내보낸다
        Photo.objects.filter(id=p.id).update(nas_item_id=1234)
        p.refresh_from_db()
        self.assertEqual(jobs.nas_item(p), 1234)
