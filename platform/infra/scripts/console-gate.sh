#!/usr/bin/env bash
# 콘솔 올리기 관문 — ① tsc(앱 · 시험) → ② vitest → ③ 백엔드 시험(MCP 도구 ↔ 화면 대응표 · 보안 머리 · nginx 신원 머리 · SPA 경로 — DB 없이) → ④ 콘솔 e2e. 하나라도 빨가면 거기서 멈춘다
#
# 쓰기: platform/infra/scripts/console-gate.sh [--release]
#   --release                올리기 판 — 대응표의 「화면을 기다리는 도구(planned) 0」 을 엄격히 재고, e2e 는 그때마다 새로 만든 빈 DB
#                            (KOORM_E2E_DATABASE_URL 과 같은 서버의 koorm_e2e_<시각> · 이 체크아웃의 alembic upgrade head · 끝나면 지운다)에서
#                            돌리며 알림 토스트가 오지 않으면 경고가 아니라 실패다(e2e/fresh_db.py · KOORM_E2E_STRICT_NOTIFY=1)
#   KOORM_E2E_DATABASE_URL   e2e 가 쓰는 시험 DB(asyncpg DSN · 필수 — 찍지 않는다). 평소에는 이 DB 를 그대로 쓰고(알림 울타리는 경고),
#                            --release 에서는 이 서버에 일회 DB 를 만든다(계정에 CREATEDB). dev 서비스(8700 · MCP · 워커)는 건드리지 않는다
#   그 밖의 e2e 환경(dist · 백엔드 python · 바이너리 · 캡처 폴더)은 platform/frontend/e2e/harness.py 머리글
# 이 스크립트는 platform/.env 를 읽지 않는다(_common.sh 를 들이지 않는다) — 시험이 dev 설정을 물려받지 않게.
# ③ 의 백엔드 시험은 DB 없이 돈다 — 백엔드 설정은 platform/.env 를 스스로 읽으므로(pydantic env_file) KOORM_DATABASE_URL 을 닿지 않는 주소로 덮어
#   DB 가 드는 시험은 건너뛰고 dev DB 에는 절대 닿지 않게 한다(콘솔 검토 10차 T3 — 합친 판의 nginx 시험 빨강을 관문이 못 잡았다).
set -euo pipefail

RELEASE=0
for a in "$@"; do
  case "$a" in
    --release) RELEASE=1 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "✗ 모르는 인자 $a — --release 만 받는다"; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
FE="$REPO_ROOT/platform/frontend"
BE="$REPO_ROOT/platform/backend"
export NO_PROXY="127.0.0.1,localhost,::1${NO_PROXY:+,$NO_PROXY}" no_proxy="127.0.0.1,localhost,::1${no_proxy:+,$no_proxy}"

# 백엔드 venv python — 이 체크아웃, 없으면(작업 트리) 주 체크아웃의 것
PY="${KOORM_E2E_PYTHON:-}"
if [ -z "$PY" ]; then
  PY="$BE/.venv/bin/python"
  if [ ! -x "$PY" ]; then
    MAIN="$(dirname "$(git -C "$REPO_ROOT" rev-parse --path-format=absolute --git-common-dir)")"
    PY="$MAIN/platform/backend/.venv/bin/python"
  fi
fi
[ -x "$PY" ] || { echo "✗ 백엔드 venv python 이 없다($PY) — KOORM_E2E_PYTHON 으로 준다"; exit 1; }
[ -x "$FE/node_modules/.bin/vitest" ] || { echo "✗ platform/frontend/node_modules 에 vitest 가 없다 — platform/frontend 에서 pnpm install"; exit 1; }
[ -n "${KOORM_E2E_DATABASE_URL:-}" ] || { echo "✗ KOORM_E2E_DATABASE_URL 이 없다 — e2e 는 관문의 한 단계다(시험 DB 를 준다)"; exit 1; }
python3 -c 'import playwright.sync_api, pytest' 2>/dev/null || { echo "✗ python3 에 playwright · pytest 가 없다 — e2e 러너"; exit 1; }

step() { printf '\n━━ %s\n' "$1"; }

step "① tsc — 앱(tsc -b) · 시험(tsconfig.test.json)"
(cd "$FE" && node_modules/.bin/tsc -b && node_modules/.bin/tsc -p tsconfig.test.json --noEmit)
echo "✓ tsc"

step "② vitest — 단위 시험"
(cd "$FE" && node_modules/.bin/vitest run)

BE_TESTS=(tests/test_ui_coverage_map.py tests/test_security_headers.py tests/test_nginx_identity_strip_1212.py tests/test_spa_fallback_1212.py)
NO_DB="postgresql+asyncpg://console-gate:no-db@127.0.0.1:1/console_gate_no_db"     # 닿지 않는 주소 — DB 시험은 건너뛴다(위 머리글)
step "③ 백엔드 시험 — MCP 도구 ↔ 화면 대응표(platform/mcp_server/ui_coverage.json) · 보안 머리 · nginx 신원 머리 · SPA 경로(DB 없이)$([ "$RELEASE" = 1 ] && echo ' — 올리기: planned 0 엄격')"
if [ "$RELEASE" = 1 ]; then
  (cd "$BE" && KOORM_RELEASE_GATE=1 KOORM_DATABASE_URL="$NO_DB" "$PY" -B -m pytest "${BE_TESTS[@]}" -q -p no:cacheprovider -rxXf)
else
  (cd "$BE" && env -u KOORM_RELEASE_GATE KOORM_DATABASE_URL="$NO_DB" "$PY" -B -m pytest "${BE_TESTS[@]}" -q -p no:cacheprovider -rxXf)
fi

if [ "$RELEASE" = 1 ]; then
  step "④ 콘솔 e2e(platform/frontend/e2e — 일회 빈 DB · 임시 API · 헤드리스 chromium · 알림 엄격)"
  (cd "$FE" && KOORM_E2E_STRICT_NOTIFY=1 PYTHONDONTWRITEBYTECODE=1 "$PY" -B e2e/fresh_db.py -- python3 -m pytest e2e -q)
else
  step "④ 콘솔 e2e(platform/frontend/e2e — 임시 API · 시험 DB · 헤드리스 chromium)"
  (cd "$FE" && env -u KOORM_E2E_STRICT_NOTIFY PYTHONDONTWRITEBYTECODE=1 python3 -m pytest e2e -q)
fi

printf '\n✓ 콘솔 관문 초록%s\n' "$([ "$RELEASE" = 1 ] && echo ' — 올리기 판' || echo ' — 대응표의 planned 는 ③ 의 XFAIL 줄(올리기 전 --release 로 0)')"
