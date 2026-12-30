#!/usr/bin/env bash
# 술고래를 쿠버네티스(k3s·traefik)에 올린다. https 는 앞단 nginx 가 맡는다.
# DB(PostgreSQL)·사진 저장소(S3 호환)는 바깥 것을 쓴다 — 이 스크립트는 api·web 만 올린다.
#
#   cp photobook.env.example photobook.env   # 비밀값 채우기
#   (01-config.yaml, 40-ingress.yaml 의 photobook.example.com 을 내 도메인으로 바꾸기. 이미지는 ghcr.io/moning02004)
#   PHOTOBOOK_TAG=v2026.12.27-1 ./deploy.sh   # GitHub Release 의 태그. 없으면 latest
#
# 환경변수 (모두 선택):
#   PHOTOBOOK_TAG       두 이미지의 태그 (기본 latest)
#   API_TAG / WEB_TAG   이미지마다 태그 (PHOTOBOOK_TAG 보다 우선)
#   KUBECTL="kubectl --context prod"
set -euo pipefail

cd "$(dirname "$0")"
ENV_FILE="${1:-photobook.env}"
NS=photobook
KUBECTL="${KUBECTL:-kubectl}"

die() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
info() { printf '\033[36m▸ %s\033[0m\n' "$*"; }
warn() { printf '\033[33m! %s\033[0m\n' "$*"; }

[ -f "$ENV_FILE" ] || die "$ENV_FILE 이 없습니다. cp photobook.env.example $ENV_FILE 후 값을 채워주세요."

# KEY=VALUE 파일(값 그대로)과 compose 식 따옴표 값을 모두 받아, 값 그대로인 임시 파일로 바꾼다
SECRET_ENV="$(mktemp)"
trap 'rm -f "$SECRET_ENV"' EXIT
chmod 600 "$SECRET_ENV"
awk '
    /^[[:space:]]*(#|$)/ { next }
    {
        sub(/^export[[:space:]]+/, "")
        i = index($0, "="); if (!i) next
        key = substr($0, 1, i - 1); value = substr($0, i + 1)
        if (value ~ /^'\''.*'\''$/) value = substr(value, 2, length(value) - 2)
        else if (value ~ /^".*"$/) {
            raw = substr(value, 2, length(value) - 2); value = ""
            for (j = 1; j <= length(raw); j++) {
                c = substr(raw, j, 1)
                if (c == "\\" && j < length(raw)) { j++; c = substr(raw, j, 1) }
                value = value c
            }
        }
        print key "=" value
    }
' "$ENV_FILE" > "$SECRET_ENV"

env_value() { sed -n "s/^$1=//p" "$SECRET_ENV" | tail -n 1; }

for key in DJANGO_SECRET_KEY DATABASE_URL S3_BUCKET S3_ACCESS_KEY_ID S3_SECRET_ACCESS_KEY; do
    value="$(env_value "$key")"
    [ -n "$value" ] && [ "$value" != "change-me" ] && [[ "$value" != *change-me* ]] || die "$ENV_FILE 의 $key 를 채워주세요."
done
case "$(env_value DATABASE_URL)" in
    postgres://*|postgresql://*) ;;
    *) die "DATABASE_URL 은 postgres://user:password@host:5432/db 형식이어야 합니다." ;;
esac
if grep -q 'AI_PROVIDER: "anthropic"' "$DIR/01-config.yaml" && [ -z "$(env_value ANTHROPIC_API_KEY)" ]; then
    warn "AI_PROVIDER 가 anthropic 인데 ANTHROPIC_API_KEY 가 비어 있습니다. 채우거나 01-config.yaml 의 AI_PROVIDER 를 바꾸세요."
fi
if grep -q 'AI_PROVIDER: "openai_compat"' "$DIR/01-config.yaml"; then
    echo "AI: 01-config.yaml 의 OPENAI_COMPAT_BASE_URL·OPENAI_COMPAT_MODEL 이 파드에서 닿는 Ollama 주소·모델인지 확인하세요."
fi

API_TAG="${API_TAG:-${PHOTOBOOK_TAG:-latest}}"
WEB_TAG="${WEB_TAG:-${PHOTOBOOK_TAG:-latest}}"
# ${API_TAG} ${WEB_TAG} 만 바꾼다
render() { sed -e "s|\${API_TAG}|${API_TAG}|g" -e "s|\${WEB_TAG}|${WEB_TAG}|g" "$@"; }

grep -q "photobook.example.com" 01-config.yaml 40-ingress.yaml && warn "01-config.yaml / 40-ingress.yaml 에 아직 photobook.example.com 이 있습니다."

info "네임스페이스"
$KUBECTL apply -f 00-namespace.yaml

info "비밀값 ($ENV_FILE → secret/photobook-secret)"
$KUBECTL -n "$NS" create secret generic photobook-secret --from-env-file="$SECRET_ENV" \
    --dry-run=client -o yaml | $KUBECTL apply -f -
$KUBECTL apply -f 01-config.yaml

info "API · 웹 · Ingress (api:$API_TAG, web:$WEB_TAG)"
render 20-api.yaml 30-web.yaml 40-ingress.yaml | $KUBECTL apply -f -

# 태그가 그대로(latest)면 yaml 이 바뀌지 않아 새 이미지를 받지 않는다. 설정이 바뀌었을 수도 있으니 다시 띄운다
[ "$API_TAG" = latest ] && $KUBECTL -n "$NS" rollout restart deployment/photobook-api
[ "$WEB_TAG" = latest ] && $KUBECTL -n "$NS" rollout restart deployment/photobook-web

$KUBECTL -n "$NS" rollout status deployment/photobook-api --timeout=300s
$KUBECTL -n "$NS" rollout status deployment/photobook-web --timeout=300s

cat <<MSG

$(printf '\033[32m✓ 올렸습니다.\033[0m')
  바깥 DB·버킷·AI 연결 확인:
    $KUBECTL -n $NS exec deploy/photobook-api -- python manage.py check_external
  첫 관리자는 화면에서 가입하거나:
    $KUBECTL -n $NS exec -it deploy/photobook-api -- python manage.py createsuperuser
MSG
