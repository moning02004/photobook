# 포토북 📸📖

시놀로지 NAS 에 쌓인 가족 사진에서 **"2026년 10월 베스트 뽑아줘"** 한 줄로 AI(집의 로컬 모델 gemma4)가 베스트를 골라
포토북을 만들고, 결과를 다시 Synology Photos 앨범·NAS 폴더·zip 으로 내보내는 앱. 투게더와 같은 통합 로그인을 쓰는 연결 앱이다.

| 폴더 | 내용 |
|---|---|
| `api/` | Django 6 + DRF. 로그인(JWT + 로그인 유지 쿠키, OIDC 통합 로그인), 그룹, 시놀로지 연결, 사진 가져오기, AI 고르기, 내보내기 |
| `web/` | Next.js 16. 화면 전부 (모바일 웹 우선). 같은 주소의 `/api/*` 로 API 를 부른다 |
| `app/` | 안드로이드 앱 (Expo). 웹을 감싼 겉껍질 — 앱 주소 `photobook://` |
| `k8s/` | 쿠버네티스(k3s·traefik) 매니페스트, 15분 주기 CronJob, `deploy.sh` |
| `docker-compose.yml` | api + web + scheduler |

## 화면

![주요 화면](docs/screenshots/00-overview.jpg)

화면별 캡처는 `docs/screenshots/`. 캡처의 사진은 만든 예시 그림이고, AI 설명·고른 이유는 gemma4 대신 같은 형식으로 답하는 가짜 서버가 낸 것이다 (모델 품질을 보여 주는 것이 아니다).

## 주요 기능

1. **AI 로 사진 고르기** — 포토북 만들기(하단 가운데 ✨)나 홈 입력칸에 부탁을 적는다.
   - 날짜·장 수는 규칙으로 먼저 읽는다 (`2026년 10월`, `지난주`, `작년 여름`, `12월 24일~25일`, `30장` …). 주제("아이가 웃는 사진")와 제목은 AI 가 읽는다.
   - 기간 안 사진 → 연속 촬영·거의 같은 사진(dHash)은 가장 선명한 것만 → 가장 흐린 10% 빼기 → 많으면 시간대별로 고르게 240장까지.
   - 비전 모델이 6장씩 보고 0~10점 + 한 줄 설명을 매긴다. **점수는 DB 에 남아 다음 포토북·다시 고르기에서 다시 매기지 않는다.**
   - 점수 높은 3배수를 글로 보내 주제에 맞게 N 장을 고르고 이유·소개글을 받는다. AI 가 꺼져 있거나 실패하면 점수(없으면 선명도) 순 + 비슷한 사진 피하기로 고른다.
   - 결과에서 사진 빼기·넣기·순서 바꾸기·표지 고르기·다시 고르기(부탁 고치기).
2. **사진 모음 (출처)** — 설정 › 사진 모음
   - **Synology Photos 공유 링크** (`https://nas/mo/sharing/…`) — NAS 계정 없이 된다.
   - **NAS 앨범** · **NAS 개인 공간 전체** — 설정 › 시놀로지 NAS 를 연결한 뒤.
   - **직접 올리기** — 사진 탭 › 올리기 (원본 그대로, HEIC 도 된다).
   - 원본은 NAS 에 그대로 두고, 여기에는 화면·AI 용 사본(webp 1600px + 480px)만 버킷에 둔다. 처음 연결한 모음은 최근 400일만 가져온다.
3. **내보내기** — 포토북 › 내보내기
   - **Synology Photos 앨범 만들기**: NAS 개인 공간에 있는 사진은 번호로 바로 새 앨범에 묶는다 (복사 없음). 보정본·공유 링크·직접 올린 사진은 업로드 폴더에 파일로 올린다.
   - **NAS 폴더에 올리기**: `업로드 폴더/포토북 이름/` 에 원본(보정했으면 보정본)을 올린다. `/home/Photos/…` 아래면 Synology Photos 가 알아서 보여 준다.
   - **NAS 에 zip 올리기** · **기기에 받기**(zip, 하루 동안 받을 수 있다).
4. **홈** — "새 사진이 등록되었어요. 확인해 보세요" (내가 마지막으로 본 뒤 들어온 사진). 누르면 새 사진만 보고, 본 것으로 표시한다.
   최근 포토북, 사진 모음 상태. 홈을 열면 확인할 때가 된 모음은 뒤에서 새 사진을 가져온다.
5. **사진 보정** — 사진 › 보정하기. 노출·대비·밝은/어두운 영역·채도·색온도·색조·바랜 느낌·비네팅, 필터 9가지,
   자르기(원본·1:1·4:5·3:2·16:9, 확대·끌어서 옮기기)·90° 돌리기·뒤집기, 누르고 있으면 원본 보기.
   원본을 받아 브라우저에서 그리고 JPEG(긴 변 4096px)로 저장한다. 보정 값이 남아 다시 열면 이어서 고친다. 원래대로 되돌리기도 된다.
6. **내가 만든 포토북** — 포토북 탭 (내가 만든 / 그룹 전체).
7. **주간 베스트 · 투게더 커버** — 모음마다 '매주 월요일 지난주 베스트 자동으로 만들기'를 켤 수 있다.
   설정 › 투게더 커버 이미지에서 만든 주소(`/api/public/cover/<토큰>`)는 늘 가장 최근 포토북의 표지 사진으로 넘겨 준다
   → 투게더 그룹 커버 이미지 주소로 넣으면 새 주간 베스트가 나올 때마다 커버가 저절로 바뀐다 (투게더 쪽에서 이 주소를 커버로 쓰게 하는 작업은 따로 필요).
8. **알림** — `TOGETHER_NOTIFY_*` 를 채우면 투게더 푸시로 '새 사진이 올라왔어요', '포토북이 완성됐어요'를 보낸다 (통합 로그인으로 들어온 사람만).

## 로그인 · 어떻게 열리나

- **통합 로그인** — 투게더와 같은 OIDC(Authentik·Keycloak 등, Auth Code + PKCE). 아이디/비밀번호도 된다.
  첫 가입자가 관리자, 그 뒤 가입은 `ALLOW_SIGNUP=1` 일 때만 (통합 로그인은 계정을 자동으로 만든다).
- **웹 (모바일 웹)**: 브라우저로 `https://<도메인>`.
- **투게더 연결 앱**: 투게더 /admin '연결 앱' 에 주소 `https://<도메인>`, 앱 스킴 `photobook` 으로 등록한다.
  앱이 깔려 있으면 앱(`photobook://open`)으로, 없으면 투게더 웹뷰로 연다. 웹뷰(UA `TogetherApp/…`)에서는 통합 로그인을 자동으로 시작한다.
- **안드로이드 앱**: `app-latest` 릴리스의 `photobook.apk`. 안드로이드 브라우저에서는 위에 "앱으로 열기"가 뜬다.

## 시놀로지 API

시놀로지는 Synology Photos API 를 공식 문서로 내지 않았다. `api/apps/synology/client.py` 는 Photos 웹 화면이 부르는 것과 같은
`SYNO.Foto.*` 호출(커뮤니티 클라이언트 synophotos·synology-api 와 같은 값)을 쓰고, 업로드만 공식 문서가 있는
`SYNO.FileStation.Upload` 로 한다. NAS 마다 API 버전이 달라 `SYNO.API.Info` 로 최대 버전을 물어 맞춘다. DSM 7.2 기준.

| 하는 일 | API |
|---|---|
| 로그인 | `SYNO.API.Auth` login (format=sid) — 세션은 암호화해 두고 끝나면(119) 한 번 다시 로그인 |
| 사진 목록 | `SYNO.Foto.Browse.Item` list (album_id · passphrase, takentime 최신순) |
| 썸네일 · 원본 | `SYNO.Foto.Thumbnail` get (size=xl) · `SYNO.Foto.Download` download |
| 앨범 | `SYNO.Foto.Browse.Album` list · `SYNO.Foto.Browse.NormalAlbum` create / add_item |
| 업로드 | `SYNO.FileStation.CreateFolder` · `SYNO.FileStation.Upload` |

- NAS 계정은 **2단계 인증을 끈 이 앱 전용 계정**을 권한다 (Synology Photos·File Station 권한, 업로드 폴더 쓰기).
- QuickConnect 주소는 안 된다. DSM 주소(`https://nas.example.com:5001`)를 쓴다. API 서버에서 닿아야 한다.
- 비밀번호를 건 공유 링크는 아직 지원하지 않는다.
- ⚠️ 실제 NAS 로는 아직 시험하지 않았다. 처음 연결할 때 `python manage.py check_external` 로 확인하고, 안 되는 호출이 있으면 알려 달라.

## DB 암호화

DB 가 새어도 쓸모없게:
- **NAS 비밀번호 · NAS 세션 · 공유 링크** 는 `FIELD_ENCRYPTION_KEYS`(Fernet, DB 와 따로 보관)로 암호화해 둔다 (`enc1:…`).
  같은 공유 링크 막기는 키로 섞은 해시(blind index)로 한다. API 응답·관리자 화면에도 비밀번호·링크 전체는 나오지 않는다.
- 사용자 비밀번호는 Django 해시, 로그인 유지 토큰은 회전·블랙리스트.
- 사진 파일은 DB 가 아니라 버킷에 있고, 서명된 주소(하루 단위 만료)로만 열린다. 업로드 때 EXIF(위치)를 지운 사본만 화면에 쓴다.
- 운영 설정은 `FIELD_ENCRYPTION_KEYS` 가 없으면 뜨지 않는다. 키 바꾸기: 새 키를 맨 앞에 붙이고 `python manage.py rotate_keys` → 옛 키 빼기.

## 성능 · 쿼리

- 목록 API(포토북·홈)는 행 수와 상관없이 쿼리 수가 같다 (테스트 `test_list_queries_do_not_grow_with_rows`). 표지는 한 번에, 개수는 `annotate`.
- 사진 목록은 `(group, -taken_at)` 색인 + 커서(찍은 시각_번호) 쪽 넘기기. 새 사진은 `(group, -added_at)` 색인.
- 가져오기: 이미 아는 사진은 한 번의 `IN` 쿼리로 거르고 `bulk_create`/`bulk_update`, 썸네일은 4개씩 동시에. 마지막 사진 시각 하루 전부터만 다시 본다.
- AI 점수는 사진마다 한 번만 (모델이 바뀌면 다시). 연속 촬영·흐린 사진은 AI 에 보내기 전에 거른다.
- 같은 모음을 두 일꾼이 동시에 가져오지 않게 한 줄 UPDATE 로 맡는다.

## 로컬 개발

```bash
# API (sqlite, 사진은 api/media)
cd api && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python manage.py migrate && .venv/bin/python manage.py runserver 8000
.venv/bin/python manage.py test && .venv/bin/ruff check .
.venv/bin/python manage.py tick          # 새 사진 확인 · 주간 베스트 · 정리 (운영은 15분마다)

# AI: 집의 Ollama
#   (맥) OLLAMA_HOST=0.0.0.0 ollama serve && ollama pull gemma4
AI_PROVIDER=openai_compat OPENAI_COMPAT_BASE_URL=http://localhost:11434/v1 OPENAI_COMPAT_MODEL=gemma4 \
  .venv/bin/python manage.py runserver 8000

# 웹 (/api 를 localhost:8000 으로 넘긴다)
cd web && npm install && npm run dev          # http://localhost:3000
npm run lint && npx tsc --noEmit && npm run build

# 앱
cd app && npm install && npm run typecheck && npm test
```

## docker compose

```bash
cp .env.example .env     # DB·버킷·AI(Ollama 주소)·암호화 키·도메인 채우기
docker compose pull && docker compose up -d
docker compose exec api python manage.py check_external
```

`api`·`web` 와 15분마다 `tick` 을 도는 `scheduler` 가 뜬다. 웹 포트(WEB_PORT) 하나만 연다.
앞단 리버스 프록시에 `client_max_body_size 70m;` (사진 원본 여러 장).

## 쿠버네티스

```bash
cd k8s
cp photobook.env.example photobook.env        # 비밀값 (DB·버킷·암호화 키·OIDC)
vi 01-config.yaml 40-ingress.yaml              # photobook.example.com → 내 도메인, Ollama 주소
PHOTOBOOK_TAG=v2026.12.30-1 ./deploy.sh
```

`50-cron.yaml` 이 15분마다 `manage.py tick` 을 돈다. 릴리스(이미지·APK)는 `main` 에 푸시하면 GitHub Actions 가 만든다 (`.github/workflows`).
