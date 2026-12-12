#!/usr/bin/env bash
# Restart ONLY the api instance (source is bind-mounted; no SIF rebuild, no
# postgres/mcp churn, no migrations). Use for backend code changes.
set -euo pipefail
. "$(dirname "$0")/_common.sh"
require_apptainer

[ -f "$API_SIF" ] || { echo "✗ api.sif missing — run build.sh first"; exit 1; }

# ⚠ 감독자가 API 를 되살리는 **유일한 경로**다. 모름을 "없음" 으로 읽어 stop 을 건너뛰면 곧바로
# `instance koorm_api already exists` 로 실패한다 — 09-18 의 실패 62회가 그것이다.
# stop 은 없는 인스턴스에 대해 무해하므로(이미 `|| true`), 모를 때는 시도하는 쪽으로 기운다.
# 내려가는 중인 인스턴스 위에 start 를 걸지 않는다 — 정말 사라질 때까지 기다리고, 상한을 넘기면 띄우지 않고 rc 1(R-04).
if ! instance_absent_for_sure "$INST_API"; then
  wait_uploads_drained || exit 1              # 진행 중 올리기가 끝난 뒤에 내린다(운영 11-26) — 넘기면 내리지 않고 rc 1
  echo "→ stop $INST_API"
  "$APPTAINER" instance stop "$INST_API" || true
  wait_instance_gone "$INST_API" || exit 1
fi

KOORM_SPA_DIST=""
if [ -f "$REPO_ROOT/platform/frontend/dist/index.html" ]; then
  KOORM_SPA_DIST=/workspace/platform/frontend/dist
fi

NET_ARGS=()
[ "${KOORM_APPT_HOST_NET:-0}" = "1" ] && NET_ARGS=(--net --network=host)

# /data 레지스트리 바인드(D9 storage 마이그레이션) — storage 가 /data/svc/kooremapper 로 이전됐고
# platform/storage 는 그쪽 심링크라, 컨테이너에 바인드하지 않으면 심링크가 깨져 기동 실패한다.
# start.sh 와 동일하게 맞춘다(이 줄들이 없어 restart-api-only 만 D9 후 깨졌었다).
KOORM_DATA_BINDS=(); _r="${HWAX_DATA_ROOT:-/data}"; case "$_r" in /*) ;; *) _r=/data ;; esac
_d="$_r/svc/kooremapper"; [ -d "$_d" ] && KOORM_DATA_BINDS+=(--bind "$_d:$_d")

echo "→ start $INST_API"
"$APPTAINER" instance start "${NET_ARGS[@]}" \
  ${KOORM_DATA_BINDS[@]+"${KOORM_DATA_BINDS[@]}"} ${KOORM_STORAGE_DIR:+--env "KOORM_STORAGE_DIR=$KOORM_STORAGE_DIR"} \
  --bind "$REPO_ROOT:/workspace" \
  --env "KOORM_API_PORT=${KOORM_API_PORT}" \
  `# 붙는 주소 — api.def 기동 줄이 읽는다(비우면 127.0.0.1 · 12-12 긴급 판)` \
  --env "KOORM_API_BIND=${KOORM_API_BIND:-127.0.0.1}" \
  --env "KOORM_DATABASE_URL=${KOORM_DATABASE_URL}" \
  --env "KOORM_JWT_SECRET=${KOORM_JWT_SECRET}" \
  --env "KOORM_CORS_ORIGINS=${KOORM_CORS_ORIGINS}" \
  --env "KOORM_SERVE_FRONTEND_DIST=${KOORM_SPA_DIST}" \
  --env "KOORM_WORKER_CONCURRENCY=${KOORM_WORKER_CONCURRENCY:-4}" \
  --env "KOORM_JOB_TIMEOUT_SEC=${KOORM_JOB_TIMEOUT_SEC:-1800}" \
  --env "KOORM_MAX_UPLOAD_MB=${KOORM_MAX_UPLOAD_MB:-512}" \
  --env "KOORM_MAX_REPORT_MB=${KOORM_MAX_REPORT_MB:-2048}" \
  --env "KOORM_HEAX_GATEWAY_SECRET=${KOORM_HEAX_GATEWAY_SECRET:-}" \
  --env "KOORM_APP_ENV=${KOORM_APP_ENV:-development}" \
  "$API_SIF" "$INST_API"
echo "✓ api restarted on :${KOORM_API_PORT}"
