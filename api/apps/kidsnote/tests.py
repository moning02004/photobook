from datetime import UTC, date, datetime
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.kidsnote import client as kn
from apps.kidsnote import worker
from apps.kidsnote.client import Child, Client, Entry, KidsnoteError, Media, parse_entry
from apps.kidsnote.models import Collection, KidsnoteAccount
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
                  [Media(503, "https://img.kidsnote.com/c.jpg", "c.jpg")],
                  raw={"id": 12, "class_name": "해님반", "num_comments": 1, "num_likes": 2,
                       "mood": "good", "temperature": 36.5, "daily_life": {"meal_status": {"display": "정량"}, "sleep": "1시간 30분"},
                       "poo_status": [{"text": "오전 9:10 / 보통"}], "weather_image": "https://x/y.png", "is_read": True}),
            Entry("report", 13, date(2026, 10, 1), "", "사진 없는 날", "해님반 선생님", "a", []),
        ]
        self.albums_data = [
            Entry("album", 21, date(2026, 10, 5), "가을 소풍", "공원에 다녀왔어요.", "해님반", "a",
                  [Media(601, "https://img.kidsnote.com/d.jpg", "d.jpg"), Media(501, "https://img.kidsnote.com/a.jpg", "a.jpg")]),
        ]

    enrollment = 70
    old_enrollments: tuple = ()
    old_reports: list = []
    asked: list

    def children(self):
        return [Child(id=7, name="민준", center="햇살어린이집", class_name="해님반", enrollment=self.enrollment,
                      enrollments=(self.enrollment, *self.old_enrollments))]

    def reports(self, child):
        self.asked = getattr(self, "asked", []) + [child.enrollment]
        return iter(self.reports_data if child.enrollment == self.enrollment else self.old_reports)

    def albums(self, child):
        return iter(self.albums_data if child.enrollment == self.enrollment else [])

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

    def upload(self, folder, name, data, content_type="application/octet-stream", mtime=None):
        self.files.append((folder, name))
        self.dates = getattr(self, "dates", []) + [mtime]
        self.blobs = getattr(self, "blobs", []) + [data]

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

    def delete_album(self, album_id):
        self.albums = {k: v for k, v in self.albums.items() if v != album_id}
        self.deleted = getattr(self, "deleted", []) + [album_id]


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

    def add_child(self, collect: dict | None = None):
        """아이를 넣고 (자동 확인은 최근 2주뿐이라 예전 글은 없다) 기간 없이 수집해 다 가져온다"""
        r = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        sid = r.json()["id"]
        worker.run_once()
        self.assertEqual(Photo.objects.filter(source_id=sid).count(), 0)  # 예전 글(2026년 10월)은 자동으로 안 가져온다
        r = self.api.post(f"/api/groups/{self.group.id}/kidsnote/collections", {"source_id": sid} | (collect or {}), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        worker.run_once()
        self.collection = Collection.objects.get(id=r.json()["id"])
        return Source.objects.get(id=sid)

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
        # 예전 글이 고쳐지면: 자동 확인(최근 2주)은 안 보고, 그 기간을 다시 수집하면 본문만 바뀐다 (사진은 다시 안 받음)
        self.kn.reports_data[1].content, self.kn.reports_data[1].modified = "낮잠을 두 시간 잤어요.", "b"
        sync.sync(src.id)
        self.assertEqual(Note.objects.get(source=src, external_id=12).content, "낮잠을 푹 잤어요.")
        self.api.post(f"/api/groups/{self.group.id}/kidsnote/collections",
                      {"source_id": src.id, "start": "2026-10-02", "end": "2026-10-02"}, format="json")
        worker.run_once()
        self.assertEqual(len(self.kn.downloads), 4)
        self.assertEqual(Note.objects.get(source=src, external_id=12).content, "낮잠을 두 시간 잤어요.")

    def test_waits_between_reports_not_between_photos(self):
        self.connect()
        rests = []

        def rest(seconds, stop):
            rests.append(seconds)
            return False
        with override_settings(KIDSNOTE_ENTRY_PAUSE_SECONDS=60), mock.patch("apps.kidsnote.sync._rest", side_effect=rest):
            self.add_child()
        # 사진 있는 글 3편(알림장 2 + 앨범 1) → 사이 2번만 쉰다, 한 글 안의 사진끼리는 안 쉰다
        self.assertEqual(len(rests), 2)
        self.assertTrue(all(55 < x <= 60 for x in rests))

    def test_rest_wakes_up_when_stopped(self):
        from apps.kidsnote import sync as kn_sync
        flags = iter([False, False, True])
        with mock.patch("apps.kidsnote.sync.clock.sleep"):
            self.assertTrue(kn_sync._rest(60, lambda: next(flags)))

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

    def test_auto_check_takes_only_recent_two_weeks(self):
        from django.utils import timezone
        self.connect()
        today = timezone.localdate()
        self.kn.reports_data.insert(0, Entry("report", 30, today, "", "오늘 일", "선생님", "a",
                                             [Media(700, "https://img.kidsnote.com/t.jpg", "t.jpg")]))
        r = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json")
        worker.run_once()
        self.assertEqual(list(Photo.objects.filter(source_id=r.json()["id"]).values_list("external_id", flat=True)), [700])

    def test_collect_only_the_period(self):
        self.connect()
        src = self.add_child({"start": "2026-10-02", "end": "2026-10-03"})
        self.assertEqual(sorted(Note.objects.filter(source=src).values_list("external_id", flat=True)), [11, 12])
        c = self.collection
        self.assertEqual((c.status, c.notes, c.photos), (Collection.DONE, 2, 3))
        listed = self.api.get(f"/api/groups/{self.group.id}/kidsnote/collections").json()
        self.assertEqual((listed[0]["child"], listed[0]["start"], listed[0]["status"], listed[0]["created_by"]),
                         ("민준", "2026-10-02", "done", "mom"))

    def test_stop_while_collecting(self):
        self.connect()
        r = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json")
        sid = r.json()["id"]
        cid = self.api.post(f"/api/groups/{self.group.id}/kidsnote/collections", {"source_id": sid}, format="json").json()["id"]
        real = self.kn.download

        def download_then_stop(url):  # 첫 글을 받는 동안 관리자가 중단을 누른다
            self.api.post(f"/api/kidsnote/collections/{cid}/stop")
            return real(url)
        self.kn.download = download_then_stop
        worker.run_once()
        c = Collection.objects.get(id=cid)
        self.assertEqual(c.status, Collection.STOPPED)
        self.assertEqual(Note.objects.filter(source_id=sid).count(), 1)  # 지금 글까지만
        self.assertEqual(Source.objects.get(id=sid).sync_status, "idle")
        # 같은 기간을 다시 하면 이어서 (받은 사진은 건너뜀)
        self.kn.download = real
        before = len(self.kn.downloads)
        self.api.post(f"/api/groups/{self.group.id}/kidsnote/collections", {"source_id": sid}, format="json")
        worker.run_once()
        self.assertEqual(len(self.kn.downloads) - before, 2)  # 남은 사진만 (c, d)

    def test_stop_before_start_and_one_at_a_time(self):
        self.connect()
        sid = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json").json()["id"]
        url = f"/api/groups/{self.group.id}/kidsnote/collections"
        cid = self.api.post(url, {"source_id": sid, "start": "2026-10-01"}, format="json").json()["id"]
        self.assertEqual(self.api.post(url, {"source_id": sid}, format="json").status_code, 400)  # 하나씩
        self.assertEqual(self.api.post(url, {"source_id": sid, "start": "2026-10-05", "end": "2026-10-01"},
                                       format="json").status_code, 400)
        self.assertEqual(self.api.post(f"/api/kidsnote/collections/{cid}/stop").json()["status"], "stopped")
        worker.run_once()
        self.assertEqual(self.kn.downloads, [])

    def test_cut_off_collection_is_picked_up_again(self):
        from datetime import timedelta

        from django.utils import timezone
        self.connect()
        sid = self.api.post(f"/api/groups/{self.group.id}/kidsnote/children", {"child_id": 7}, format="json").json()["id"]
        old = timezone.now() - timedelta(minutes=30)
        c = Collection.objects.create(source_id=sid, status=Collection.RUNNING, heartbeat_at=old)
        Source.objects.filter(id=sid).update(sync_status="running", sync_started_at=old)
        worker.run_once()
        c.refresh_from_db()
        self.assertEqual(c.status, Collection.DONE)
        self.assertEqual(Photo.objects.filter(source_id=sid).count(), 4)

    def test_admin_page_lists_notes_with_photos(self):
        self.connect()
        src = self.add_child()
        url = f"/api/groups/{self.group.id}/notes"
        d = self.api.get(url).json()
        self.assertEqual([n["id"] for n in d["items"]],
                         list(Note.objects.filter(source=src).order_by("-date", "-id").values_list("id", flat=True)))
        self.assertEqual((d["stats"]["notes"], d["stats"]["reports"], d["stats"]["albums"], d["stats"]["photos"]), (4, 3, 1, 4))
        first = d["items"][0]  # 10월 5일 앨범
        self.assertEqual((first["kind"], first["title"], first["child"], len(first["photos"])), ("album", "가을 소풍", "민준", 1))
        self.assertTrue(first["photos"][0]["thumb_url"])
        # 알림장만 · 검색 · 다음 쪽
        self.assertEqual({n["kind"] for n in self.api.get(url + "?kind=report").json()["items"]}, {"report"})
        self.assertEqual([n["content"] for n in self.api.get(url + "?q=낮잠").json()["items"]], ["낮잠을 푹 잤어요."])
        page1 = self.api.get(url + "?limit=2").json()
        page2 = self.api.get(url + f"?limit=2&before={page1['next']}").json()
        self.assertEqual(len(page1["items"]) + len(page2["items"]), 4)
        self.assertIsNone(page2["next"])
        self.assertNotIn("stats", page2)

    def test_notes_are_for_members_and_not_n_plus_one(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from apps.groups.models import Membership
        self.connect()
        self.add_child()
        url = f"/api/groups/{self.group.id}/notes?limit=50"
        with CaptureQueriesContext(connection) as ctx:
            self.api.get(url)
        few = len(ctx)
        for i in range(10):  # 글이 늘어도 쿼리 수는 같다
            n = Note.objects.create(source=Source.objects.get(kind=Source.KIDSNOTE), kind="report", external_id=900 + i,
                                    date=date(2026, 9, 1 + i), content="x")
            Photo.objects.filter(id=Photo.objects.first().id).update(note=n)
        with CaptureQueriesContext(connection) as ctx:
            self.api.get(url)
        self.assertEqual(len(ctx), few)
        self.api.force_authenticate(self.other)
        self.assertEqual(self.api.get(url).status_code, 404)  # 그룹 밖 (있는지도 알리지 않는다)
        Membership.objects.create(group=self.group, user=self.other)
        self.assertEqual(self.api.get(url).status_code, 200)  # 멤버는 읽을 수 있다

    def test_class_changed_reads_new_and_old_class(self):
        self.connect()
        src = self.add_child()
        self.assertEqual(src.enrollment_id, 70)
        # 3월에 새 반으로: 새 등록(80)에 새 글, 예전 반(70)에는 예전 글과 그 반에서만 보이던 글
        old = self.kn.reports_data
        self.kn.enrollment, self.kn.old_enrollments = 80, (70,)
        self.kn.old_reports = [*old, Entry("report", 14, date(2026, 9, 30), "", "예전 반 글", "해님반 선생님", "a",
                                           [Media(504, "https://img.kidsnote.com/e.jpg", "e.jpg")])]
        self.kn.reports_data = [Entry("report", 31, date(2026, 12, 28), "", "새 반 첫날", "별님반 선생님", "a",
                                      [Media(701, "https://img.kidsnote.com/f.jpg", "f.jpg")])]
        self.kn.asked = []
        self.api.post(f"/api/groups/{self.group.id}/kidsnote/collections", {"source_id": src.id}, format="json")
        worker.run_once()
        src.refresh_from_db()
        self.assertEqual(src.enrollment_id, 80)  # 지금 반을 적어 둔다
        self.assertEqual(self.kn.asked, [80, 70])  # 두 반 모두 본다
        self.assertEqual(set(Note.objects.filter(source=src).values_list("external_id", flat=True)), {11, 12, 13, 14, 21, 31})
        self.assertEqual(Note.objects.filter(source=src).count(), 6)  # 같은 글은 한 번만
        self.assertTrue(self.kn.downloads[-2].endswith(("f.jpg", "e.jpg")) and self.kn.downloads[-1].endswith(("f.jpg", "e.jpg")))
        self.assertEqual(len(self.kn.downloads), 6)  # 새로 받은 건 두 장뿐

    def test_note_detail_keeps_raw_and_shows_only_present_records(self):
        self.connect()
        self.add_child()
        n = Note.objects.get(external_id=12)
        d = self.api.get(f"/api/notes/{n.id}").json()
        self.assertEqual(d["records"], [{"label": "기분", "value": "좋음"}, {"label": "체온", "value": "36.5℃"},
                                        {"label": "식사", "value": "정량"}, {"label": "수면", "value": "1시간 30분"},
                                        {"label": "배변", "value": "오전 9:10 / 보통"}])
        self.assertEqual((d["likes"], d["comments"], d["class_name"], len(d["photos"])), (2, 1, "해님반", 1))
        self.assertEqual((d["newer"], d["older"]), (Note.objects.get(external_id=11).id, Note.objects.get(external_id=13).id))
        plain = self.api.get(f"/api/notes/{Note.objects.get(external_id=13).id}").json()
        self.assertEqual((plain["records"], plain["likes"], plain["photos"]), ([], None, []))  # 없으면 비운다
        # 여러 날 한꺼번에 (PDF): 기간 · 오래된 순
        url = f"/api/groups/{self.group.id}/notes?from=2026-10-01&to=2026-10-03&order=asc&limit=100"
        self.assertEqual([x["date"] for x in self.api.get(url).json()["items"]], ["2026-10-01", "2026-10-02", "2026-10-03"])
        # 전에 받은 글(원본 없음)은 다음 수집 때 글만 다시 저장된다 — 사진은 다시 안 받는다
        Note.objects.update(raw="", modified="old")
        before = len(self.kn.downloads)
        self.api.post(f"/api/groups/{self.group.id}/kidsnote/collections", {"source_id": n.source_id}, format="json")
        worker.run_once()
        self.assertEqual(len(self.kn.downloads), before)
        self.assertIn("36.5", Note.objects.get(external_id=12).raw)

    def test_notes_pdf_choices_all_ai_text(self):
        from apps.photos.models import Book, BookItem
        self.connect()
        src = self.add_child()
        url = f"/api/groups/{self.group.id}/notes?order=asc&limit=100"
        days = lambda q: [(x["date"], len(x["photos"]), bool(x["content"])) for x in self.api.get(url + q).json()["items"]]  # noqa: E731
        every = days("")
        with_photos = [d for d in every if d[1]]
        self.assertTrue(0 < len(with_photos) < len(every))
        # 글 빼기: 사진 있는 날만, 글은 비움
        self.assertEqual(days("&text=0"), [(d, n, False) for d, n, _ in with_photos])
        # 사진 빼기: 모든 날, 사진 없이
        self.assertEqual(days("&photos=none"), [(d, 0, t) for d, _, t in every])
        self.assertEqual(self.api.get(url + "&photos=none&text=0").status_code, 400)
        # 사진 없는 날 빼기: 글은 그대로
        self.assertEqual(days("&photo_days=1"), with_photos)
        self.assertEqual(self.api.get(url + "&photos=none&photo_days=1").status_code, 400)
        # 다음 쪽 (오래된 순)
        p1 = self.api.get(url.replace("limit=100", "limit=2")).json()
        p2 = self.api.get(url.replace("limit=100", "limit=100") + f"&after={p1['next']}").json()
        self.assertEqual([x["date"] for x in p1["items"] + p2["items"]], [d for d, _, _ in every])
        # AI 추천: 포토북이 고른 사진만
        r = self.api.post(f"/api/groups/{self.group.id}/books", {"prompt": "웃는 사진", "start": "2026-10-01", "end": "2026-10-31",
                                                                  "source_ids": [src.id], "notes": {"text": False}}, format="json")
        self.assertEqual(r.status_code, 201)
        book = Book.objects.get(id=r.json()["id"])
        self.assertEqual(book.criteria["notes"], {"text": False, "photo_days": False})
        if book.status == Book.DONE:
            self.assertTrue(book.title.endswith("알림장"), book.title)
        picked = Photo.objects.filter(source=src, note__isnull=False).order_by("taken_at").first()
        BookItem.objects.filter(book=book).delete()
        BookItem.objects.create(book=book, photo=picked, position=0)
        Book.objects.filter(id=book.id).update(criteria={"start": "2026-10-01", "end": "2026-10-31", "notes": {"text": False}})
        self.assertEqual(days(f"&book={book.id}&text=0"), [(picked.note.date.isoformat(), 1, False)])
        self.assertEqual(sum(n for _, n, _ in days(f"&book={book.id}")), 1)  # 글은 모든 날, 사진은 고른 것만
        self.assertEqual(self.api.get(url + "&book=999999").status_code, 404)

    def test_nas_gets_taken_date_not_upload_date(self):
        import io

        from PIL import Image

        from apps.kidsnote.nas import with_date
        taken = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
        buf = io.BytesIO()
        Image.new("RGB", (8, 8), "red").save(buf, "JPEG")
        plain = buf.getvalue()
        dated = with_date(plain, taken)
        img = Image.open(io.BytesIO(dated))
        img.load()  # 그림은 그대로 읽힌다
        self.assertEqual(img.getexif().get_ifd(0x8769)[0x9003], "2026:11:01 21:00:00")  # 한국 시각
        self.assertEqual(with_date(dated, datetime(2020, 1, 1, tzinfo=UTC)), dated)  # 있으면 그대로
        self.assertEqual(with_date(b"RIFF....WEBP", taken), b"RIFF....WEBP")
        self.assertEqual(dated[len(dated) - len(plain) + 2:], plain[2:])  # 다시 압축하지 않음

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
        taken = list(album_photos.order_by("taken_at").values_list("taken_at", flat=True))
        self.assertEqual(sorted(nas.dates), taken)  # 파일 날짜 = 찍은 날 (올린 날 아님)
        self.assertEqual(nas.albums, {"키즈노트": 77})
        self.assertTrue(all(p.nas_in_album and p.nas_item_id for p in album_photos))
        self.assertEqual(KidsnoteAccount.objects.get().nas_album_id, 77)
        self.assertEqual(self.delays[0], 10)  # 올리고 10초 뒤에 앨범에 넣는다
        # 다음 확인에 다시 넣지 않는다
        before = list(nas.added)
        with mock.patch.object(NasConnection, "client", return_value=nas):
            sync.sync(src.id)
        self.assertEqual(nas.added, before)

    def test_stop_when_server_restarted_mid_collection_is_immediate(self):
        from datetime import timedelta
        self.connect()
        src = self.add_child()
        c = Collection.objects.create(source=src, status=Collection.RUNNING, created_by=self.user,
                                      heartbeat_at=timezone.now() - timedelta(minutes=4))  # 돌던 서버가 내려감
        Source.objects.filter(id=src.id).update(sync_status="running", sync_started_at=timezone.now() - timedelta(minutes=4))
        d = self.api.post(f"/api/kidsnote/collections/{c.id}/stop").json()
        self.assertEqual(d["status"], "stopped")  # '멈추는 중'에 머물지 않는다
        src.refresh_from_db()
        self.assertEqual(src.sync_status, "idle")
        # 살아 있는(방금 표시한) 수집은 지금 알림장까지 기다린다
        c2 = Collection.objects.create(source=src, status=Collection.RUNNING, created_by=self.user, heartbeat_at=timezone.now())
        self.assertEqual(self.api.post(f"/api/kidsnote/collections/{c2.id}/stop").json()["status"], "running")

    def test_storage_hiccup_on_nas_step_does_not_fail_collection(self):
        from botocore.exceptions import ClientError
        NasConnection.objects.create(group=self.group, base_url="https://nas", account="a", password="p")
        nas = FakeNas()
        down = ClientError({"Error": {"Code": "ServiceUnavailable", "Message": "retry"}}, "GetObject")
        with mock.patch.object(NasConnection, "client", return_value=nas), \
                mock.patch("apps.kidsnote.nas.storage.get_bytes", side_effect=down):
            self.connect()
            src = self.add_child()
        self.collection.refresh_from_db()
        self.assertEqual(self.collection.status, "done")  # 수집은 끝까지
        self.assertIn("사진 저장소", self.collection.error)
        self.assertEqual(Photo.objects.filter(source=src).exclude(key="").count(), 4)
        self.assertFalse(nas.files)
        # 저장소가 돌아오면 다음에 이어서 올린다
        with mock.patch.object(NasConnection, "client", return_value=nas):
            sync.sync(src.id)
        self.assertEqual(len(nas.files), 1)

    def test_admin_nas_settings_and_redo_upload(self):
        class Now:  # 스레드 대신 바로
            def __init__(self, target, args, **kw):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)

        NasConnection.objects.create(group=self.group, base_url="https://nas", account="a", password="p")
        nas = FakeNas()
        url = f"/api/groups/{self.group.id}/kidsnote/nas"
        with mock.patch.object(NasConnection, "client", return_value=nas), mock.patch("apps.kidsnote.nas.threading.Thread", Now):
            self.connect()
            src = self.add_child()
            d = self.api.get(url).json()
            self.assertEqual((d["total"], d["uploaded"], d["in_album"], d["running"]), (1, 1, 1, False))
            # 알림장 사진까지 + 새 앨범 이름 → 지금 올리기: 남은 것만 새 폴더로
            d = self.api.patch(url, {"nas_save": "all", "nas_album_name": " 우리 아이  키즈노트 "}, format="json").json()
            self.assertEqual((d["nas_album_name"], d["total"], d["uploaded"]), ("우리 아이 키즈노트", 4, 1))
            self.assertEqual(self.api.patch(url, {"nas_album_name": " "}, format="json").status_code, 400)
            nas.files.clear()
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.api.post(url, {}, format="json").status_code, 202)
            self.assertEqual({f for f, _ in nas.files}, {"/home/Photos/우리 아이 키즈노트/민준"})
            self.assertEqual(len(nas.files), 3)
            self.assertIn("우리 아이 키즈노트", nas.albums)
            # 처음부터 다시 (앨범 지우고): 다 다시 올리고 앨범을 새로 만든다
            nas.files.clear()
            album = KidsnoteAccount.objects.get().nas_album_id
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.api.post(url, {"redo": True, "delete_album": True}, format="json").status_code, 202)
            self.assertEqual(nas.deleted, [album])
            self.assertEqual(len(nas.files), 4)
            d = self.api.get(url).json()
            self.assertEqual((d["total"], d["uploaded"], d["in_album"], d["running"], d["error"]), (4, 4, 4, False, ""))
            self.assertEqual(Photo.objects.filter(source=src, nas_in_album=True).count(), 4)
        # NAS 가 아직 색인 전이면: 기다려 보고, 그래도 안 되면 이유를 남긴다
        nas.folder_id = lambda path: None
        with mock.patch.object(NasConnection, "client", return_value=nas), mock.patch("apps.kidsnote.nas.threading.Thread", Now), \
                mock.patch("time.sleep") as slept, self.captureOnCommitCallbacks(execute=True):
            self.api.post(url, {"redo": True}, format="json")
        self.assertEqual(slept.call_count, 300)  # 10초씩 서른 번 (1초마다 중단을 본다)
        d = self.api.get(url).json()
        self.assertEqual((d["uploaded"], d["in_album"]), (4, 0))
        self.assertIn("색인", d["error"])
        # 중단: 지금 사진까지 올리고 멈춘다 (올린 것은 남고, 다음에 이어서)
        nas.files.clear()
        real_upload = nas.upload

        def upload_then_stop(*a, **kw):
            real_upload(*a, **kw)
            if len(nas.files) == 1:
                self.api.post(url + "/stop")
        nas.upload = upload_then_stop
        with mock.patch.object(NasConnection, "client", return_value=nas), mock.patch("apps.kidsnote.nas.threading.Thread", Now), \
                mock.patch("time.sleep"), self.captureOnCommitCallbacks(execute=True):
            self.api.post(url, {"redo": True}, format="json")
        self.assertEqual(len(nas.files), 1)
        d = self.api.get(url).json()
        self.assertEqual((d["running"], d["stop_requested"], d["uploaded"]), (False, True, 1))
        # 돌던 서버가 내려가 끊긴 올리기는 중단을 누르면 바로 멈춘다
        from datetime import timedelta
        KidsnoteAccount.objects.update(nas_started_at=timezone.now() - timedelta(minutes=5), nas_stop_requested=False)
        self.assertEqual(self.api.get(url).json()["running"], True)
        self.assertEqual(self.api.post(url + "/stop").json()["running"], False)
        # 도는 중이면 또 시작하지 않는다 · 관리자만
        KidsnoteAccount.objects.update(nas_started_at=timezone.now())
        self.assertEqual(self.api.post(url, {}, format="json").status_code, 400)
        from apps.groups.models import Membership
        Membership.objects.create(group=self.group, user=self.other)
        self.api.force_authenticate(self.other)
        self.assertEqual(self.api.get(url).status_code, 403)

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
