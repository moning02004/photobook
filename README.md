# 술고래 🐋🍷

가족이 함께 쓰는 술 기록 앱. 술병 사진을 찍으면 AI 가 라벨을 읽고 웹에서 어떤 술인지·특징·보통 가격을 찾아 오고,
오늘 마신 기록(평가, 산 값·산 곳)을 남기면 한 달 통계로 "어떤 와인을 즐겼고 어떤 위스키는 영 아니었는지"를 보여 준다.

| 폴더 | 내용 |
|---|---|
| `api/` | Django 6 + DRF. 로그인(JWT + 로그인 유지 쿠키, OIDC 통합 로그인), 그룹, 술장·기록, AI 분석, 통계 |
| `web/` | Next.js 16. 화면 전부. 같은 주소의 `/api/*` 로 API 를 부른다 |
| `app/` | 안드로이드 앱 (Expo). 웹을 감싼 겉껍질 — 앱 주소 `photobook://` |
| `k8s/` | 쿠버네티스(k3s·traefik) 매니페스트와 `deploy.sh` |
| `docker-compose.yml` | api + web 두 컨테이너 |

## 어떻게 열리나

- **웹**: 브라우저로 `https://<도메인>`.
- **투게더 연결 앱**: 투게더에서 연결 앱으로 들어가면 술고래 앱이 깔려 있을 때는 앱(`photobook://open`)으로,
  없으면 투게더 안의 웹뷰로 연다. 웹뷰(UA `TogetherApp/…`)에서는 통합 로그인을 자동으로 시작한다.
  투게더 연결 앱 등록 값: 주소 `https://<도메인>`, 앱 스킴 `photobook`.
- **안드로이드 앱**: `app-latest` 릴리스의 `photobook.apk`. 안드로이드 브라우저에서 웹을 열면 위에 "앱으로 열기"가 뜬다
  (앱이 있으면 지금 화면 그대로 앱으로, 없으면 APK 받기). `ANDROID_CERT_SHA256` 을 넣으면 https 링크도 앱으로 바로 열린다(App Links).

## 주요 기능

1. **통합 로그인** — 먹보기와 같은 OIDC(Authentik·Keycloak 등, Auth Code + PKCE). 아이디/비밀번호도 된다.
   첫 가입자가 관리자가 되고, 그 뒤 가입은 `ALLOW_SIGNUP=1` 일 때만 (통합 로그인은 계정을 자동으로 만든다).
2. **사진 → AI 분석** — Claude(`claude-opus-5-5`)가 라벨을 읽고 **웹 검색**으로 종류·생산자·산지·도수·향과 맛·
   어울리는 음식·한국 보통 가격·참고 페이지를 찾는다. 분석은 서버 뒤에서 돌고 화면은 결과를 기다린다(보통 20~40초).
   그룹 술장에 같은 술이 있으면 그 술로 이어 기록한다. AI 결과는 기록 전에 고칠 수 있다.
3. **오늘 마신 기록** — 최고 / 괜찮음 / 영 아니었음, 마신 날, 메모, 사진 여러 장, **산 값(선택)**.
   산 값은 보통 가격(AI 가 찾은 범위) 또는 그룹이 예전에 산 값과 비교해 "싸게 샀다 · 제값 · 비쌌다"를 알려 준다.
4. **가족 그룹** — 로그인하면 마지막에 쓰던 그룹으로. 그룹이 없으면 만들거나 초대 코드로 들어간다.
   설정에서 그룹 추가·전환, 초대 코드 공유/새로 만들기, 아이디로 멤버 넣기, 관리자 지정, 내보내기·나가기.
   **술장** — 마신 술이 호두나무 술장(가로 5칸 × 4단, 20병씩 한 장)에 병 모양으로 꽂힌다. 목록으로도 볼 수 있다.
5. **어두운 바 조명** — 밤 남색에서 버건디로 번지는 색. 라이트(기본)·다크 테마, 설정 → 화면에서 고른다.
6. **한 달 통계** — 횟수·마신 날·마신 술·최고였던 횟수, 6개월 추이, 마신 날 달력, 종류별, 와인/위스키 세부 종류·나라와
   "즐긴 것 / 영 아니었던 것", 또 마시고 싶은 술, 잘 샀나(싸게·제값·비싸게), 멤버별. 멤버 하나만 골라 볼 수도 있다.
   술값 합계는 보여 주지 않는다. 통계는 홈 맨 위 카드를 누르면 열린다.
7. **추천** (하단 메뉴) — 마신 술(0~5개)과 **원하는 맛**을 고르면, 우리 평가·메모와 좋아한/별로였던 술을 보고
   좋아할 만한 술 4개를 이유와 함께 추천한다. 원하는 맛은 종류마다 기준이 다르다 (`api/apps/drinks/taste.py` 한 곳에서 정의):
   와인(종류·당도·탄닌·산도·바디·향), 위스키(종류·피트·바디·도수·향), 맥주(스타일·쓴맛·바디·향),
   막걸리·전통주(종류·단맛·탄산·산미·향), 사케(등급·맛·향·온도), 증류주(종류·단맛·마시는 법·향), 소주(종류·도수·맛).
   마신 술 없이 맛만으로도 된다. 바라는 점(예산·선물용 등)도 줄 수 있다.
   AI 는 `AI_PROVIDER` 를 따른다 (집의 Ollama 면 웹 검색 없이 모델이 아는 만큼). 지난 추천 10개가 남는다.

## 바깥 DB · 사진 저장소

이 저장소는 DB 와 파일 저장소를 띄우지 않는다. 이미 구축된 것을 환경 변수로 연결한다.

- **PostgreSQL**: `DATABASE_URL=postgres://user:pass@host:5432/photobook?sslmode=require`
- **S3 호환 버킷** (RustFS·MinIO·Cloudflare R2·AWS S3): `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`,
  `S3_PREFIX`(기본 `photobook/`, 다른 앱과 버킷을 나눠 쓸 때).
  기본(`STORAGE_PROXY=1`)은 사진을 API 가 서명된 주소(`/api/files/…?exp&sig`)로 내준다 → 버킷을 바깥에 열 필요가 없다.
  사진은 올릴 때 회전을 바로잡고 webp 로 줄여(1600px + 480px 썸네일) 저장한다.
- 연결 확인: `python manage.py check_external` (DB·버킷 쓰기/읽기/지우기·AI 설정).

## AI 설정 (사진 분석 · 추천)

AI 는 두 군데에 쓴다: 사진으로 술 알아보기, 추천(마신 술을 고르면 좋아할 만한 술 4개).
추천에는 고른 술의 이름·특징·우리 평가·메모와 좋아한/별로였던 술 목록만 보낸다 (누가 마셨는지·산 값·사진은 보내지 않는다).

| 값 | 설명 |
|---|---|
| `AI_PROVIDER` | `openai_compat`(맥 스튜디오 Ollama 같은 OpenAI 호환 서버, 웹 검색 없음) · `anthropic`(Claude + 웹 검색) · `none`(끔) |
| `OPENAI_COMPAT_BASE_URL` | Ollama 면 `http://<맥 주소>:11434/v1`. API 컨테이너·파드에서 닿아야 한다 (맥에서 `OLLAMA_HOST=0.0.0.0 ollama serve`) |
| `OPENAI_COMPAT_MODEL` | `ollama list` 의 이름. 사진 분석까지 쓰려면 비전 모델(예: `gemma3:27b`, `qwen2.5vl:32b`). 추천만이면 아무 모델 |
| `OPENAI_COMPAT_API_KEY` | Ollama 는 비움 |
| `AI_TIMEOUT_SECONDS` | 한 번 부를 때 기다리는 시간 (기본 180, 로컬 큰 모델이면 300 정도) |
| `ANTHROPIC_API_KEY` | 서버의 `.env` / 쿠버네티스 Secret 에만 넣는다. 웹·앱에는 들어가지 않는다 |
| `ANTHROPIC_MODEL` | 기본 `claude-opus-5-5` |
| `AI_EFFORT` | `low` · `medium`(기본) · `high` — 높을수록 정확하지만 느리고 비싸다 |
| `BOTTLE_LOOKUP` | `1`(기본) — 술을 알아보면 웹에서 병 사진을 찾아 비전 모델이 병 모양·색만 읽어 술장에 그린다(사진은 저장 안 함). 이미 있는 술은 `python manage.py find_bottles` |
| `TOGETHER_NOTIFY_URL` · `TOGETHER_NOTIFY_KEY` | 투게더 푸시 빌리기 — 찍은 술이 캐비넷에 들어가면 '캐비넷에 추가했어요' 알림(통합 로그인으로 들어온 사람만). URL 예 `https://together.example.com/api/v1/linked-apps/notify`, 키는 투게더 /admin '연결 앱' › '알림 키 만들기' |
| `AI_WEB_SEARCH_MAX_USES` | 한 번 분석에 웹 검색 최대 횟수 (기본 5) |
| `ANTHROPIC_FALLBACKS` | `default`(기본): Claude 가 정책상 답을 거절하면 서버가 다른 모델로 이어서 답한다. `off` 로 끈다 |

분석·추천은 사용자당 시간에 각각 20번까지(`analysis`·`recommend` throttle). 웹 검색은 Anthropic 요금표의 검색 요금이 따로 붙는다.

## 로컬 개발

```bash
# API (sqlite, 사진은 api/media)
cd api && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python manage.py migrate && .venv/bin/python manage.py runserver 8000
.venv/bin/python manage.py test && .venv/bin/ruff check .

# 웹 (/api 를 localhost:8000 으로 넘긴다)
cd web && npm install && npm run dev          # http://localhost:3000
npm run lint && npx tsc --noEmit && npm run build

# 앱
cd app && npm install && npm run typecheck && npm test
```

AI 를 로컬에서 쓰려면 API 를 띄우는 셸에 `AI_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=…` 를 준다.

## docker compose

```bash
cp .env.example .env     # DB·버킷·AI·도메인 채우기, PHOTOBOOK_IMAGE=ghcr.io/<github 아이디>
docker compose pull      # 릴리스된 이미지를 받는다 (compose 는 빌드하지 않는다)
docker compose up -d     # 웹 포트(WEB_PORT, 기본 3000) 하나만 연다. /api 는 웹이 api 컨테이너로 넘긴다
docker compose exec api python manage.py check_external
```

앞단 리버스 프록시에서 https 를 붙여 `WEB_PORT` 로 보낸다. 처음 들어온 사람이 화면에서 가입하면 관리자가 된다.
이미지 태그는 `.env` 의 `PHOTOBOOK_TAG`(릴리스 태그 또는 `latest`). 새 버전은 `docker compose pull && docker compose up -d`.
GHCR 패키지가 비공개면 서버에서 한 번 `docker login ghcr.io` (read:packages 토큰).

## 쿠버네티스 (nginx → traefik)

```
https ─▶ 앞단 nginx ─http─▶ traefik Ingress ─▶ /api → photobook-api,  / → photobook-web
```

```bash
cd k8s
cp photobook.env.example photobook.env        # 비밀값 (DB·버킷·AI 키·OIDC)
vi 01-config.yaml 40-ingress.yaml              # photobook.example.com → 내 도메인
# 이미지: ghcr.io/moning02004/photobook-{api,web} (20-api.yaml, 30-web.yaml)
PHOTOBOOK_TAG=v2026.12.27-1 ./deploy.sh
```

- API 는 initContainer 가 마이그레이션한 뒤 뜬다. 파드에 남는 데이터가 없어 `replicas` 를 늘려도 된다.
- 앞단 nginx 에는 `client_max_body_size 30m;`, `proxy_set_header Host $host;`, `X-Forwarded-Proto $scheme;` 를 넣는다.
- k3s traefik 이 nginx 가 보낸 `X-Forwarded-*` 를 믿게 하려면 `k8s/traefik-config.yaml.example` 을 참고한다.

## 릴리스 (자동)

`main` 에 푸시하면 `.github/workflows/release.yaml` 이

1. 태그를 정한다: **`v{한국 날짜}-{번호}`** — 번호는 날짜와 상관없이 기존 `v…-N` 중 가장 큰 번호 + 1
   (예: `v2026.12.27-1` → `v2026.12.27-2` → `v2026.12.28-3`). 겹치는 푸시는 하나씩 돌아 번호가 겹치지 않는다.
2. `ghcr.io/<owner>/photobook-api:<태그>`, `photobook-web:<태그>` (와 `latest`)를 amd64/arm64 로 빌드해 올린다.
3. 이미지가 다 올라간 뒤에 git 태그와 GitHub Release 를 만든다 (실패하면 태그도 생기지 않는다).

`app/` 이나 문서만 바뀐 푸시는 건너뛴다. 웹 이미지에는 주소·비밀값이 들어가지 않아 같은 이미지를 어디서나 쓴다.

**안드로이드 앱**은 `.github/workflows/android.yaml` 이 `app/` 이 바뀔 때 `app-v{날짜}-{번호}` 릴리스와
`app-latest`(늘 최신 `photobook.apk` + `version.json`)를 만든다.
저장소 설정: Variables `EXPO_PUBLIC_WEB_URL`, Secrets `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`,
`ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` (없으면 공개된 디버그 키로 서명).

### 앱 안에서 업데이트

- **앱(APK)**: 앱이 켤 때와 6시간마다 `app-latest/version.json` 을 보고, 새 버전이면 위에 카드를 띄운다.
  와이파이면 미리 받아 두고(모바일 데이터면 크기를 보여 주고 물어본다), sha256 을 확인한 뒤 **설치** 를 누르면 안드로이드 설치 화면이 뜬다.
  처음 한 번은 '이 출처의 앱 설치 허용'을 묻는다. 설정 → 앱 → '업데이트 확인'으로 바로 확인할 수도 있다.
- **화면(웹)**: 서버에 새 릴리스를 올리면, 이미 열린 화면(앱·투게더 웹뷰·브라우저)이 다시 볼 때와 15분마다 `/version.json` 을 보고
  '새 버전이 나왔어요 · 새로고침'을 띄운다. 대부분의 변경은 이것으로 끝나고, 앱 껍데기가 바뀔 때만 APK 업데이트가 필요하다.
- 주의: 덮어 설치는 **서명 키가 같아야** 된다. 서명 키 Secrets 는 가족에게 앱을 처음 나눠 주기 **전에** 넣는다
  (디버그 키로 깔린 앱은 나중에 키를 바꾸면 업데이트가 안 되고, 지우고 다시 깔아야 한다).
  저장소가 비공개면 휴대폰이 릴리스 파일을 받지 못하니, 공개 저장소이거나 `EXPO_PUBLIC_UPDATE_URL`·APK 를 공개된 곳에 둔다.

PR 과 다른 브랜치는 `ci.yaml` 이 API(ruff·마이그레이션 확인·테스트)와 웹(lint·타입·빌드)을 검사한다.

## 통합 로그인 (OIDC) 설정

IdP 에 클라이언트를 만들고 Redirect URI 로 `https://<도메인>/api/auth/oidc/callback` 을 등록한 뒤
`OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI` 를 넣는다 (먹보기와 같은 방식).
같은 이메일의 기존 계정은 연결(`OIDC_LINK_EXISTING`), 처음 보는 사람은 계정 생성(`OIDC_CREATE_USERS`).
