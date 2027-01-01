"""키즈노트 웹이 쓰는 주소로 알림장·앨범을 읽는다 (공식 API 가 없다 — 사이트가 바뀌면 여기만 고친다).

  로그인     POST /api/web/login/  {"username","password","remember_me"}  → sessionid 쿠키
  내 정보    GET  /api/v1/me/info/                (세션 확인)
  아이       GET  /api/v1/me/children/
  알림장     GET  /api/v1_2/children/<아이>/reports/?page_size=&tz=Asia/Seoul   (results · next)
  앨범       GET  /api/v1_3/children/<아이>/albums/?page_size=&tz=Asia/Seoul

내 아이 기록을 내 계정으로 천천히 가져오는 용도: 목록 요청 사이 KIDSNOTE_PAUSE_SECONDS, 429 면 기다렸다가 다시.
응답 모양은 버전마다 조금씩 달라 여러 이름을 차례로 본다.
"""
import ipaddress
import logging
import socket
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import parse_qs, urlparse

import requests
from django.conf import settings

log = logging.getLogger(__name__)

BASE = "https://www.kidsnote.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")


class KidsnoteError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class Child:
    id: int
    name: str
    center: str = ""
    class_name: str = ""
    enrollment: int | None = None
    enrollments: tuple[int, ...] = ()  # 지금 반과 예전 반(들) — 반이 바뀌면 새로 생긴다


@dataclass
class Media:
    id: int
    url: str            # 원본 (없으면 가장 큰 것)
    filename: str


@dataclass
class Entry:
    """알림장 하나 또는 앨범 하나"""
    kind: str           # report | album
    id: int
    date: date
    title: str
    content: str
    author: str
    modified: str       # 바뀌었는지 보는 값 (수정 시각 · 댓글 수 · 저장 방식 판)
    images: list[Media] = field(default_factory=list)
    raw: dict = field(default_factory=dict)  # 받은 글 정보 (사진 목록 뺌)


def _first(d: dict, *keys, default=None):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return default


def _as_date(v) -> date | None:
    if not v:
        return None
    s = str(v)
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date() if "T" in s else date.fromisoformat(s[:10])
    except ValueError:
        return None


def _media_list(d: dict) -> list[Media]:
    raw = _first(d, "attached_images", "attached_pictures", "pictures", "images", default=[])
    if isinstance(raw, dict):
        raw = [raw]
    out: list[Media] = []
    for i, m in enumerate(raw if isinstance(raw, list) else []):
        if isinstance(m, str):
            m = {"original": m}
        if not isinstance(m, dict):
            continue
        url = _first(m, "original", "url", "src", "high", "large", "high_resize", "large_resize")
        if not url:
            continue
        try:
            mid = int(m.get("id") or 0)
        except (TypeError, ValueError):
            mid = 0
        name = _first(m, "original_file_name", "file_name", "filename", "name") or \
            (urlparse(str(url)).path.rsplit("/", 1)[-1] or f"kidsnote_{mid or i}.jpg")
        out.append(Media(id=mid, url=str(url), filename=str(name)[:200]))
    return out


RAW_VERSION = "r2"  # 글 정보를 통째로 두기 시작한 판 (전에 받은 글도 한 번 다시 저장된다 — 사진은 다시 안 받음)
_MEDIA_KEYS = {"attached_images", "attached_pictures", "pictures", "images", "attached_image", "picture",
               "attached_video", "video", "attached_videos", "attached_files", "files", "attachments"}


def parse_entry(kind: str, d: dict) -> Entry | None:
    try:
        eid = int(d["id"])
    except (KeyError, TypeError, ValueError):
        return None
    day = _as_date(_first(d, "date_written", "date_event", "date", "created", "modified"))
    if day is None:
        return None
    author = _first(d, "author_name", "teacher_name", "class_name", default="")
    if isinstance(d.get("author"), dict):
        author = _first(d["author"], "name", "username", default=author)
    text = _first(d, "content", "body", "report", default="")
    return Entry(kind=kind, id=eid, date=day, title=str(_first(d, "title", default=""))[:200], content=str(text),
                 author=str(author)[:80], modified=f"{d.get('modified', '')}|{d.get('num_comments', '')}|{RAW_VERSION}",
                 images=_media_list(d), raw={k: v for k, v in d.items() if k not in _MEDIA_KEYS})


def _public_url(url: str) -> bool:
    """http(s) 이고 바깥 주소인지 (이름이면 DNS 로 풀어 사설·루프백·링크로컬이 하나라도 있으면 거절)"""
    p = urlparse(url)
    host = p.hostname or ""
    if p.scheme not in ("http", "https") or not host or host == "localhost" or host.endswith((".local", ".internal")):
        return False
    try:
        addrs = [ipaddress.ip_address(host)]  # 주소에 IP 가 바로 적혀 있으면 그대로
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
        except OSError:
            return False
        addrs = [ipaddress.ip_address(i[4][0]) for i in infos]
    for ip in addrs:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


class Client:
    """세션 쿠키(sessionid) 하나로. 끊기면 아이디·비밀번호로 한 번 다시 로그인한다 (on_session 으로 새 쿠키를 저장)"""

    def __init__(self, username: str, password: str, *, session: str = "", on_session=None, pause: float | None = None):
        self.username, self.password = username, password
        self.on_session = on_session
        self.pause = settings.KIDSNOTE_PAUSE_SECONDS if pause is None else pause
        self.http = requests.Session()
        self.http.headers.update({"User-Agent": UA, "Accept": "application/json", "Accept-Language": "ko-KR,ko;q=0.9"})
        if session:
            self.http.cookies.set("sessionid", session, domain="www.kidsnote.com")
        self._last = 0.0
        self._lock = threading.Lock()

    @property
    def session(self) -> str:
        return self.http.cookies.get("sessionid", domain="www.kidsnote.com") or self.http.cookies.get("sessionid") or ""

    # ---- 기본 -----------------------------------------------------------------

    def _wait(self, pause: float | None = None):
        with self._lock:
            gap = (self.pause if pause is None else pause) - (time.monotonic() - self._last)
            if gap > 0:
                time.sleep(gap)
            self._last = time.monotonic()

    def _request(self, method: str, url: str, pause: float | None = None, **kw) -> requests.Response:
        timeout = settings.KIDSNOTE_TIMEOUT_SECONDS
        for attempt in range(4):
            self._wait(pause)
            try:
                r = self.http.request(method, url, timeout=timeout, **kw)
            except requests.RequestException as e:
                if attempt == 3:
                    raise KidsnoteError(f"키즈노트에 닿지 않아요 ({e.__class__.__name__}).") from None
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code in (429, 503) and attempt < 3:
                try:
                    wait = min(120.0, float(r.headers.get("Retry-After") or 0)) or 10.0 * (attempt + 1)
                except ValueError:
                    wait = 10.0 * (attempt + 1)
                log.info("키즈노트가 잠시 쉬래요 (%s), %.0f초 기다림", r.status_code, wait)
                time.sleep(wait)
                continue
            if r.status_code in (500, 502, 504) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            return r
        return r

    def login(self) -> str:
        if not self.username or not self.password:
            raise KidsnoteError("키즈노트 아이디와 비밀번호가 없어요.")
        self.http.cookies.clear()
        r = self._request("POST", f"{BASE}/api/web/login/",
                          json={"username": self.username.strip().lower(), "password": self.password, "remember_me": True},
                          headers={"Origin": BASE, "Referer": f"{BASE}/kr/login", "Content-Type": "application/json"})
        body = {}
        try:
            body = r.json()
        except ValueError:
            pass
        if r.status_code >= 400 or not self.session:
            code = str((body or {}).get("err_code") or (body or {}).get("code") or "")
            if code == "blocked":
                raise KidsnoteError("키즈노트가 이 계정의 로그인을 잠시 막았어요. 키즈노트 앱에서 확인해 주세요.", r.status_code)
            if r.status_code in (400, 401, 403, 404):
                raise KidsnoteError("키즈노트 아이디 또는 비밀번호가 맞지 않아요. "
                                    "카카오·네이버로 가입한 계정은 키즈노트 앱에서 비밀번호를 만든 뒤 넣어 주세요.", r.status_code)
            raise KidsnoteError(f"키즈노트에 로그인하지 못했어요 (HTTP {r.status_code}).", r.status_code)
        if self.on_session:
            self.on_session(self.session)
        return self.session

    def get(self, path_or_url: str, params: dict | None = None, headers: dict | None = None) -> dict | list:
        url = path_or_url if path_or_url.startswith("http") else f"{BASE}{path_or_url}"
        if not url.startswith(BASE + "/"):
            raise KidsnoteError("키즈노트 주소가 아니에요.")
        if not self.session:
            self.login()
        r = self._request("GET", url, params=params, headers=headers)
        if r.status_code in (401, 403):
            self.login()
            r = self._request("GET", url, params=params, headers=headers)
        if r.status_code >= 400:
            raise KidsnoteError(f"키즈노트가 요청을 받지 않았어요 (HTTP {r.status_code}).", r.status_code)
        try:
            return r.json()
        except ValueError:
            raise KidsnoteError("키즈노트 답을 읽지 못했어요.") from None

    # ---- 읽기 -----------------------------------------------------------------

    def check(self) -> dict:
        data = self.get("/api/v1/me/info/")
        return data if isinstance(data, dict) else {}

    def children(self) -> list[Child]:
        data = self.get("/api/v1/me/children/")
        rows = data.get("results", data.get("children", [])) if isinstance(data, dict) else data
        out = []
        for c in rows or []:
            if not isinstance(c, dict) or not c.get("id"):
                continue
            enr = c.get("enrollment") or c.get("enrollments") or {}
            all_enr = [x for x in (enr if isinstance(enr, list) else [enr]) if isinstance(x, dict)]
            ids = []
            for x in all_enr:
                try:
                    if x.get("id") and int(x["id"]) not in ids:
                        ids.append(int(x["id"]))
                except (TypeError, ValueError):
                    pass
            enr = all_enr[0] if all_enr else {}
            center = enr.get("center_name") or (enr["center"].get("name") if isinstance(enr.get("center"), dict) else "")
            cls = enr.get("class_name") or (enr["belong_to_class"].get("name")
                                            if isinstance(enr.get("belong_to_class"), dict) else "")
            try:
                enr_id = int(enr.get("id")) if enr.get("id") else None
            except (TypeError, ValueError):
                enr_id = None
            out.append(Child(id=int(c["id"]), name=str(c.get("name") or "아이")[:40], center=str(center or "")[:60],
                             class_name=str(cls or "")[:60], enrollment=enr_id, enrollments=tuple(ids)))
        return out

    def _pages(self, path: str, kind: str, enrollment: int | None, max_pages: int):
        params: dict | None = {"page_size": settings.KIDSNOTE_PAGE_SIZE, "tz": "Asia/Seoul"}
        headers = {"X-ENROLLMENT": str(enrollment)} if enrollment else None
        url = path
        for _ in range(max_pages):
            data = self.get(url, params, headers)
            rows = data.get("results", []) if isinstance(data, dict) else data
            for d in rows or []:
                if isinstance(d, dict) and (e := parse_entry(kind, d)):
                    yield e
            nxt = data.get("next") if isinstance(data, dict) else None
            if not nxt or not rows:
                return
            if str(nxt).startswith("http"):
                url, params = str(nxt), None  # 다음 쪽 주소에 조건이 다 들어 있다
                q = parse_qs(urlparse(url).query)
                if "page_size" not in q:
                    params = {"page_size": settings.KIDSNOTE_PAGE_SIZE, "tz": "Asia/Seoul"}
            else:
                params = {"page_size": settings.KIDSNOTE_PAGE_SIZE, "tz": "Asia/Seoul", "page": nxt}

    def reports(self, child: Child, max_pages: int = 200):
        """최신순"""
        return self._pages(f"/api/v1_2/children/{child.id}/reports/", "report", child.enrollment, max_pages)

    def albums(self, child: Child, max_pages: int = 200):
        return self._pages(f"/api/v1_3/children/{child.id}/albums/", "album", child.enrollment, max_pages)

    def download(self, url: str) -> bytes:
        """첨부 사진 원본 (키즈노트가 준 주소 — 키즈노트가 쓰는 저장소·CDN 이라 호스트는 정하지 않는다).
        서버 안쪽(사설·루프백 주소)으로는 가지 않는다. 로그인 쿠키는 www.kidsnote.com 에만 붙는다."""
        if not _public_url(url):
            log.warning("키즈노트 사진 주소를 받지 않음: %s", urlparse(url).hostname)
            raise KidsnoteError(f"사진 주소를 받지 않았어요 ({urlparse(url).hostname}).")
        # 한 글의 사진은 잇달아 받는다 (글과 글 사이는 sync 가 KIDSNOTE_ENTRY_PAUSE_SECONDS 쉰다)
        for _ in range(4):  # 저장소가 다른 주소로 넘기면 그 주소도 바깥인지 보고 따라간다
            r = self._request("GET", url, pause=min(self.pause, 1.0), headers={"Accept": "image/*"}, allow_redirects=False)
            if r.status_code not in (301, 302, 303, 307, 308) or not r.headers.get("Location"):
                break
            url = requests.compat.urljoin(url, r.headers["Location"])
            if not _public_url(url):
                raise KidsnoteError(f"사진 주소를 받지 않았어요 ({urlparse(url).hostname}).")
        if r.status_code >= 400:
            raise KidsnoteError(f"사진을 받지 못했어요 (HTTP {r.status_code}).", r.status_code)
        return r.content
