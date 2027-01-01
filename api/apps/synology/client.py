"""시놀로지 NAS 의 Synology Photos·File Station 웹 API.

시놀로지는 Photos API(SYNO.Foto.*)를 공식 문서로 내지 않았다. 아래는 Photos 웹 화면이 부르는 것과 같은 호출이며
(커뮤니티 클라이언트 synophotos·synology-api·nology-api 와 같은 값) DSM 7.x 에서 쓴다.
업로드는 공식 문서가 있는 File Station API(SYNO.FileStation.Upload)로 한다 — 개인 공간이면 /home/Photos 아래에
올리면 Synology Photos 가 알아서 색인한다.

  로그인       SYNO.API.Auth login (format=sid) → 이후 모든 호출에 _sid
  사진 목록    SYNO.Foto.Browse.Item list (album_id / folder_id / passphrase, sort_by=takentime)
  썸네일       SYNO.Foto.Thumbnail get (id, cache_key, type=unit, size=sm|m|xl)
  원본         SYNO.Foto.Download download (item_id=[id])
  앨범         SYNO.Foto.Browse.Album list · SYNO.Foto.Browse.NormalAlbum create/add_item
  업로드       SYNO.FileStation.CreateFolder · SYNO.FileStation.Upload
  공유 링크    https://nas/mo/sharing/<passphrase> → 같은 Browse.Item·Thumbnail·Download 에 passphrase 를 붙인다

API 버전은 NAS 마다 다를 수 있어 SYNO.API.Info 로 한 번 물어 본 최대 버전과 우리가 아는 버전 중 낮은 것을 쓴다.
"""
import json
import logging
import re
import threading
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlparse

import requests
from django.conf import settings

log = logging.getLogger(__name__)

# 우리가 아는 버전 (이보다 NAS 가 낮으면 NAS 것을 쓴다)
KNOWN = {
    "SYNO.API.Auth": 6,
    "SYNO.Foto.Browse.Item": 4,
    "SYNO.Foto.Browse.Album": 4,
    "SYNO.Foto.Browse.NormalAlbum": 1,
    "SYNO.Foto.Browse.Folder": 2,
    "SYNO.Foto.Thumbnail": 2,
    "SYNO.Foto.Download": 2,
    "SYNO.FileStation.Upload": 2,
    "SYNO.FileStation.CreateFolder": 2,
}
ERRORS = {
    400: "아이디 또는 비밀번호가 맞지 않아요.",
    401: "계정이 꺼져 있어요.",
    402: "권한이 없어요.",
    403: "2단계 인증 코드가 필요해요. 이 앱 전용 계정(2단계 인증 끔)을 만들어 주세요.",
    404: "2단계 인증 코드가 맞지 않아요.",
    407: "로그인을 너무 많이 틀려 NAS 가 막았어요. NAS 의 자동 차단 목록을 확인해 주세요.",
    105: "권한이 없어요. Synology Photos 를 쓸 수 있는 계정인지 확인해 주세요.",
    106: "NAS 세션이 끝났어요.",
    119: "NAS 세션이 끝났어요.",
    120: "NAS 가 요청 값을 받지 않았어요.",
    641: "공유 링크가 없거나 만료됐어요.",
}
ITEM_ADDITIONAL = ["thumbnail", "resolution", "orientation", "exif", "gps", "tag", "person"]
SHARE_RE = re.compile(r"/(?:photo/)?mo/sharing/([A-Za-z0-9_-]+)")


class SynologyError(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


@dataclass
class Item:
    id: int
    filename: str
    taken_at: datetime | None
    width: int
    height: int
    cache_key: str
    type: str          # photo | video | live
    filesize: int
    exif: dict
    tags: list[str]
    people: list[str]

    @classmethod
    def from_api(cls, d: dict) -> "Item":
        add = d.get("additional") or {}
        res = add.get("resolution") or {}
        thumb = add.get("thumbnail") or {}
        t = d.get("time")
        return cls(
            id=int(d["id"]), filename=str(d.get("filename", ""))[:255],
            taken_at=datetime.fromtimestamp(int(t), UTC) if t else None,
            width=int(res.get("width") or 0), height=int(res.get("height") or 0),
            cache_key=str(thumb.get("cache_key") or ""), type=str(d.get("type") or "photo"),
            filesize=int(d.get("filesize") or 0), exif=add.get("exif") or {},
            tags=[str(x.get("name", "")) for x in add.get("tag") or [] if isinstance(x, dict)][:20],
            people=[str(x.get("name", "")) for x in add.get("person") or [] if isinstance(x, dict) and x.get("name")][:20],
        )


def parse_share_link(url: str) -> tuple[str, str]:
    """공유 링크 → (NAS 주소, passphrase). 예: https://nas.example.com:5001/mo/sharing/AbC123 , …/photo/mo/sharing/AbC123"""
    url = (url or "").strip()
    u = urlparse(url)
    m = SHARE_RE.search(u.path or "")
    if u.scheme not in ("http", "https") or not u.netloc or not m:
        raise SynologyError("Synology Photos 공유 링크가 아니에요. '…/mo/sharing/…' 주소를 넣어 주세요.")
    prefix = u.path[:m.start()]  # 역방향 프록시로 /photo 아래에 열었을 때
    if prefix.endswith("/photo"):
        prefix = prefix[: -len("/photo")]
    return f"{u.scheme}://{u.netloc}{prefix}".rstrip("/"), m.group(1)


def normalize_base_url(url: str) -> str:
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https") or not u.netloc:
        raise SynologyError("NAS 주소는 https://nas.example.com:5001 처럼 적어 주세요.")
    path = u.path.rstrip("/")
    for tail in ("/webapi", "/photo"):
        if path.endswith(tail):
            path = path[: -len(tail)]
    return f"{u.scheme}://{u.netloc}{path}"


_warned: set[str] = set()


def _quiet_insecure_warning(base: str) -> None:
    import warnings

    from urllib3.exceptions import InsecureRequestWarning
    warnings.filterwarnings("ignore", category=InsecureRequestWarning)
    if base not in _warned:
        _warned.add(base)
        log.warning("%s: 인증서 확인을 끄고 연결해요 (NAS 설정의 '자체 서명 인증서 허용').", base)


class Client:
    """NAS 하나. sid 를 들고 있다가 끝나면(119) 한 번 다시 로그인한다.

    account/password 가 없고 passphrase 만 있으면 공유 링크 손님으로 부른다 (로그인 없이).
    on_session(sid) 는 새로 로그인했을 때 불린다 → 암호화해 DB 에 두고 다음 요청에서 다시 쓴다 (로그인 횟수 줄이기).
    """

    def __init__(self, base_url: str, account: str = "", password: str = "", *, sid: str = "", passphrase: str = "",
                 verify: bool | None = None, on_session=None):
        self.base = normalize_base_url(base_url)
        self.account, self.password, self.sid, self.passphrase = account, password, sid, passphrase
        self.on_session = on_session
        self.http = requests.Session()
        self.http.verify = settings.SYNOLOGY_VERIFY_SSL if verify is None else verify
        if not self.http.verify:  # 사용자가 고른 것: 요청마다 찍히는 경고 대신 한 번만
            _quiet_insecure_warning(self.base)
        self.http.headers["User-Agent"] = "Photobook/1.0"
        self._versions: dict[str, tuple[str, int]] | None = None
        self._share_ready = False
        # 공유 링크 손님은 NAS 에 따라 /webapi 또는 /mo/sharing/webapi 로 받는다 (처음 것이 안 되면 바꿔 본다)
        self._prefix = ""
        # 미리보기를 여러 스레드가 함께 받는다: 세션이 끝나면 한 스레드만 다시 로그인하고 나머지는 새 세션으로 다시
        self._login_lock = threading.Lock()
        self._local = threading.local()

    # ---- 기본 ----------------------------------------------------------------

    @property
    def entry(self) -> str:
        return f"{self.base}/webapi/entry.cgi"

    def versions(self) -> dict[str, tuple[str, int]]:
        if self._versions is None:
            try:
                r = self.http.get(f"{self.base}/webapi/query.cgi", timeout=settings.SYNOLOGY_TIMEOUT_SECONDS, params={
                    "api": "SYNO.API.Info", "version": 1, "method": "query", "query": ",".join(KNOWN)})
                data = r.json().get("data") or {}
            except (requests.RequestException, ValueError) as e:
                raise SynologyError(f"NAS 에 닿지 않아요 ({e.__class__.__name__}). 주소·포트를 확인해 주세요.") from None
            self._versions = {name: (info.get("path", "entry.cgi"), int(info.get("maxVersion", 1)))
                              for name, info in data.items()}
        return self._versions

    def _version(self, api: str) -> tuple[str, int]:
        if self._prefix:
            return f"{self.base}{self._prefix}/webapi/entry.cgi", KNOWN.get(api, 1)
        path, max_v = self.versions().get(api, ("entry.cgi", KNOWN.get(api, 1)))
        return f"{self.base}/webapi/{path}", min(max_v, KNOWN.get(api, 1))

    @property
    def guest(self) -> bool:
        return bool(self.passphrase and not self.account)

    def login(self) -> str:
        if not self.account:
            raise SynologyError("NAS 계정이 없어요.")
        url, v = self._version("SYNO.API.Auth")
        data = self._send(url, {"api": "SYNO.API.Auth", "version": v, "method": "login", "account": self.account,
                                "passwd": self.password, "session": "SynologyPhotos", "format": "sid"},
                          auth=False, method="POST")
        self.sid = data.get("sid", "")
        if not self.sid:
            raise SynologyError("NAS 로그인 답에 세션이 없어요.")
        if self.on_session:
            self.on_session(self.sid)
        return self.sid

    def logout(self) -> None:
        if self.sid:
            try:
                url, v = self._version("SYNO.API.Auth")
                self.http.get(url, params={"api": "SYNO.API.Auth", "version": v, "method": "logout",
                                           "session": "SynologyPhotos", "_sid": self.sid}, timeout=5)
            except requests.RequestException:
                pass

    def _prepare_share(self) -> None:
        """공유 링크 손님: 링크 화면을 한 번 열어 NAS 가 주는 손님 쿠키(sharing_sid)를 받는다"""
        if self._share_ready:
            return
        try:
            self.http.get(f"{self.base}/mo/sharing/{self.passphrase}", timeout=settings.SYNOLOGY_TIMEOUT_SECONDS)
        except requests.RequestException as e:
            raise SynologyError(f"공유 링크를 열지 못했어요 ({e.__class__.__name__}).") from None
        self.http.headers["X-SYNO-SHARING"] = self.passphrase
        self._share_ready = True

    def _send(self, url: str, params: dict, *, auth: bool = True, method: str = "GET", files=None, stream=False):
        params = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in params.items()}
        if auth and self.guest:
            self._prepare_share()
            params["passphrase"] = self.passphrase
        elif auth:
            if not self.sid:
                self.login()
            params["_sid"] = self.sid
        timeout = settings.SYNOLOGY_TIMEOUT_SECONDS * (6 if files or stream else 1)
        try:
            if method == "POST":
                r = self.http.post(url, data=params, files=files, timeout=timeout, stream=stream)
            else:
                r = self.http.get(url, params=params, timeout=timeout, stream=stream)
        except requests.RequestException as e:
            raise SynologyError(f"NAS 에 닿지 않아요 ({e.__class__.__name__}).") from None
        if stream:
            ctype = r.headers.get("Content-Type", "")
            if r.status_code == 200 and "json" not in ctype:
                return r
            if "json" not in ctype:
                status = r.status_code
                r.close()
                raise SynologyError(f"NAS 가 파일을 주지 않았어요 (HTTP {status}).", status)
            body = r.json()
            r.close()
        else:
            try:
                body = r.json()
            except ValueError:
                raise SynologyError(f"NAS 답을 읽지 못했어요 (HTTP {r.status_code}).") from None
        if body.get("success"):
            return body.get("data") or {}
        code = int((body.get("error") or {}).get("code") or 0)
        if code in (106, 107, 119) and auth and self.account and not getattr(self._local, "retrying", False):
            used = params.pop("_sid", None)
            with self._login_lock:
                if self.sid == used:  # 다른 스레드가 이미 새로 로그인했으면 그 세션을 쓴다
                    self.sid = ""
                    self.login()
            self._local.retrying = True
            try:
                return self._send(url, params, auth=auth, method=method, files=files, stream=stream)
            finally:
                self._local.retrying = False
        raise SynologyError(ERRORS.get(code, f"NAS 가 요청을 거절했어요 (코드 {code})."), code)

    def call(self, api: str, method: str, http: str = "GET", *, stream: bool = False, **params):
        """공유 링크 손님이 /webapi 에서 거절되면 /mo/sharing/webapi 로 한 번 더 (목록·썸네일·원본 모두)"""
        url, v = self._version(api)
        try:
            return self._send(url, {"api": api, "version": v, "method": method, **params}, method=http, stream=stream)
        except SynologyError:
            if not self.guest or self._prefix:
                raise
            self._prefix = "/mo/sharing"
            url, v = self._version(api)
            return self._send(url, {"api": api, "version": v, "method": method, **params}, method=http, stream=stream)

    # ---- Photos --------------------------------------------------------------

    def list_items(self, *, album_id: int | None = None, folder_id: int | None = None, offset: int = 0,
                   limit: int = 500) -> list[Item]:
        """찍은 시각 최신순. 공유 링크면 그 링크의 사진, 아니면 album_id/folder_id 또는 개인 공간 전체"""
        params = {"offset": offset, "limit": limit, "sort_by": "takentime", "sort_direction": "desc",
                  "additional": ITEM_ADDITIONAL}
        if album_id:
            params["album_id"] = album_id
        if folder_id:
            params["folder_id"] = folder_id
        data = self.call("SYNO.Foto.Browse.Item", "list", **params)
        return [Item.from_api(d) for d in data.get("list", [])]

    def iter_items(self, *, album_id: int | None = None, folder_id: int | None = None, since: datetime | None = None,
                   page: int = 500, max_items: int = 20000):
        """최신순으로 다 돈다. since 보다 오래된 사진이 나오면 멈춘다 (새 사진만 가져오기)"""
        offset = 0
        while offset < max_items:
            items = self.list_items(album_id=album_id, folder_id=folder_id, offset=offset, limit=page)
            for it in items:
                if since and it.taken_at and it.taken_at < since:
                    return
                yield it
            if len(items) < page:
                return
            offset += page

    def thumbnail(self, item_id: int, cache_key: str, size: str = "xl") -> bytes:
        """큰 미리보기가 아직 없거나(색인 중·특이한 형식) 못 주면 작은 것으로"""
        sizes = [size] + [s for s in ("m", "sm") if s != size]
        for i, s in enumerate(sizes):
            try:
                r = self._stream("SYNO.Foto.Thumbnail", "get", id=item_id, cache_key=cache_key, type="unit", size=s)
            except SynologyError as e:
                if e.code in (105, 106, 107, 119) or i == len(sizes) - 1:
                    raise
                continue
            try:
                return r.content
            finally:
                r.close()
        raise SynologyError("NAS 가 미리보기를 주지 않았어요.")

    def download(self, item_id: int):
        """원본 사진 (스트림 응답, 쓰고 나면 close)"""
        return self._stream("SYNO.Foto.Download", "download", item_id=[item_id], force_download="true",
                            download_type="source")

    def _stream(self, api: str, method: str, **params):
        return self.call(api, method, stream=True, **params)

    def albums(self, limit: int = 500) -> list[dict]:
        data = self.call("SYNO.Foto.Browse.Album", "list", offset=0, limit=limit, category="normal_share_with_me",
                         sort_by="start_time", sort_direction="desc")
        return [{"id": a["id"], "name": a.get("name", ""), "item_count": a.get("item_count", 0)}
                for a in data.get("list", [])]

    def create_album(self, name: str, item_ids: list[int]) -> int:
        data = self.call("SYNO.Foto.Browse.NormalAlbum", "create", http="POST", name=json.dumps(name), item=item_ids[:1])
        album_id = int((data.get("album") or {}).get("id") or 0)
        if not album_id:
            raise SynologyError("NAS 가 앨범을 만들지 못했어요.")
        if len(item_ids) > 1:
            self.add_to_album(album_id, item_ids[1:])
        return album_id

    def find_album(self, name: str) -> int | None:
        """내 앨범 중 이름이 같은 것 (여러 개면 사진이 가장 많은 것)"""
        want = unicodedata.normalize("NFC", name.strip())
        same = [a for a in self.albums(limit=1000) if unicodedata.normalize("NFC", a["name"].strip()) == want]
        return max(same, key=lambda a: a["item_count"])["id"] if same else None

    def folder_id(self, path: str) -> int | None:
        """Synology Photos 개인 공간 폴더 번호: '/키즈노트/민준' (아직 색인 전이면 None)"""
        data = self.call("SYNO.Foto.Browse.Folder", "get")
        cur = int((data.get("folder") or {}).get("id") or 0)
        for part in [x for x in path.strip("/").split("/") if x]:
            found = None
            offset = 0
            while found is None:
                rows = self.call("SYNO.Foto.Browse.Folder", "list", id=cur, offset=offset, limit=500).get("list", [])
                want = unicodedata.normalize("NFC", part)
                found = next((f["id"] for f in rows if unicodedata.normalize(
                    "NFC", str(f.get("name", "")).rstrip("/").rsplit("/", 1)[-1]) == want), None)
                if len(rows) < 500:
                    break
                offset += 500
            if found is None:
                return None
            cur = int(found)
        return cur

    def delete_album(self, album_id: int) -> None:
        """앨범만 지운다 (사진 파일은 NAS 에 그대로)"""
        self.call("SYNO.Foto.Browse.Album", "delete", http="POST", id=[album_id])

    def add_to_album(self, album_id: int, item_ids: list[int]) -> None:
        for i in range(0, len(item_ids), 100):
            self.call("SYNO.Foto.Browse.NormalAlbum", "add_item", http="POST", id=album_id, item=item_ids[i:i + 100])

    # ---- File Station (업로드) -------------------------------------------------

    def create_folder(self, parent: str, name: str) -> str:
        self.call("SYNO.FileStation.CreateFolder", "create", http="POST", folder_path=json.dumps([parent]),
                  name=json.dumps([name]), force_parent="true")
        return f"{parent.rstrip('/')}/{name}"

    def upload(self, folder: str, filename: str, data, content_type: str = "application/octet-stream",
               mtime: datetime | None = None) -> None:
        """mtime: 파일 날짜 (찍은 날짜가 파일에 없으면 Synology Photos 는 이 날짜로 보여 준다. 주지 않으면 올린 때)"""
        url, v = self._version("SYNO.FileStation.Upload")
        if not self.sid:
            self.login()
        # File Station 업로드는 _sid 를 주소에 두어야 한다 (본문 순서: path → overwrite → file)
        target = f"{url}?api=SYNO.FileStation.Upload&version={v}&method=upload&_sid={self.sid}"
        fields = [("path", (None, folder)), ("create_parents", (None, "true")), ("overwrite", (None, "true"))]
        if mtime is not None:
            ms = str(int(mtime.timestamp() * 1000))
            fields += [("mtime", (None, ms)), ("crtime", (None, ms))]
        fields.append(("file", (filename, data, content_type)))
        try:
            r = self.http.post(target, files=fields, timeout=settings.SYNOLOGY_TIMEOUT_SECONDS * 10)
            body = r.json()
        except (requests.RequestException, ValueError) as e:
            raise SynologyError(f"NAS 에 올리지 못했어요 ({e.__class__.__name__}).") from None
        if not body.get("success"):
            code = int((body.get("error") or {}).get("code") or 0)
            raise SynologyError(ERRORS.get(code, f"NAS 에 올리지 못했어요 (코드 {code})."), code)

    # ---- 확인 ------------------------------------------------------------------

    def check(self) -> dict:
        """연결 확인: 로그인(또는 공유 링크 열기) + 사진 하나 보기"""
        items = self.list_items(limit=1)
        return {"ok": True, "sample": items[0].filename if items else None}
