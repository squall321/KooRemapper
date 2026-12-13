#!/usr/bin/env bash
# KooRemapper prod 배포 아티팩트를 Google Drive(rclone)로 publish 한다 — HEAXHub dist-to-drive 와
# 동일 패턴. 폐쇄망 운영서버(Docker Hub/PyPI/GitHub 차단, Drive 는 도달)가 git·빌드 없이
# 아티팩트를 받아 뜰 수 있게 한다.
#
# 올리는 것(모두 gitignore 라 git pull 로 안 감):
#   - platform/backend/bin/KooRemapper   (glibc≤2.35 compat 바이너리 — debian:12 빌더 산출)
#   - platform/frontend/dist             (standalone + portal(index.portal.html) 듀얼 빌드)
#   - platform/infra/apptainer/cli.sif   (배치잡용 자체완결 CLI, 있으면)
#   - THIRD_PARTY_NOTICES.md · koorm-licenses.tar.gz (제3자 고지와 라이선스 원문 — 2026-12-04 · 이 리포의 MIT 원문 LICENSE — 2026-12-05)
#
# 게시물에는 BUILD_INFO.txt 도 같이 올라간다 — 어느 소스로 만든 바이너리인지(커밋·브랜치·
# 해시·빌드 방법) 운영에서 되짚을 수 있게. 바이너리는 모두 'version 1.8.0' 만 찍으므로
# 이 파일이 유일한 추적 정보다.
#
# ONLINE 빌드 호스트에서, 빌드까지 한 번에:
#   bash platform/infra/scripts/dist-to-drive.sh --build   # compat 빌드+듀얼 프론트+cli.sif 후 publish
#   bash platform/infra/scripts/dist-to-drive.sh           # 이미 빌드된 산출물만 publish
#   bash platform/infra/scripts/dist-to-drive.sh --dry-run # 스테이지만 만들어 보여주고 업로드는 하지 않음
#   (glibc 를 확인 못 하는 호스트에서 알고 넘기려면 --allow-unknown-glibc)
#
# platform/.env 필요:  KOORM_DRIVE_REMOTE=<rclone remote>:KooRemapper/dist
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLATFORM_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
REPO_ROOT="$(cd "$PLATFORM_ROOT/.." && pwd)"
cd "$REPO_ROOT"

# platform/.env 가 없을 때 &&-체인이 1 을 반환해 set -e 로 스크립트가 아무 말 없이 죽었다 — return 0 으로 끊는다.
env_get() { [ -f platform/.env ] || return 0; sed -n "s/^$1=//p" platform/.env | tail -1 | sed 's/^["'"'"']//; s/["'"'"']$//'; }
KOORM_DRIVE_REMOTE="${KOORM_DRIVE_REMOTE:-$(env_get KOORM_DRIVE_REMOTE)}"
KOORM_DRIVE_RETAIN="${KOORM_DRIVE_RETAIN:-$(env_get KOORM_DRIVE_RETAIN)}"

DO_BUILD=0; DRY_RUN=0; ALLOW_UNKNOWN_GLIBC=0
for a in "$@"; do
  case "$a" in
    --build)   DO_BUILD=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --allow-unknown-glibc) ALLOW_UNKNOWN_GLIBC=1 ;;
    *) echo "✗ 알 수 없는 인자: $a  (--build | --dry-run | --allow-unknown-glibc)"; exit 1 ;;
  esac
done

# 컨테이너 허용 glibc 상한 — **실사용 소비자 중 최솟값**이다(2026-09-25 실측 `ldd --version`).
#   SmartTwinPreprocessor.sif  2.35   ← pyKooCAE REMAP 체인이 돌리는 그것. 가장 낮다
#   cli.sif                    2.36
#   api.sif / mcp.sif          2.41   (Debian 13 trixie)
# ⚠ 계획서가 적은 "2.37 이상 거절" 은 **두 칸 느슨하다.** 2.36 을 요구하는 바이너리는 그 관문을
# 통과하고도 REMAP 체인에서 실행 자체가 안 된다. 그래서 최솟값을 택한다. 소비자가 바뀌면
# 이 숫자와 위 표를 같이 고쳐야 한다 — 숫자만 조용히 바꾸지 마라.
MAX_GLIBC="2.35"

# "$1 <= $2" (둘 다 2.35 꼴). 글롭 비교(`GLIBC_2.3[7-9]*`)를 쓰지 않는 이유 — 2.40 처럼
# minor 가 두 자리로 넘어가면 패턴이 통째로 빗나간다.
glibc_le() { [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -1)" = "$1" ]; }

if [ "$DRY_RUN" = "0" ]; then
  command -v rclone >/dev/null 2>&1 || { echo "✗ rclone 미설치 (https://rclone.org/install/)"; exit 1; }
fi
REMOTE="${KOORM_DRIVE_REMOTE:-}"
if [ -z "$REMOTE" ]; then
  [ "$DRY_RUN" = "1" ] || { echo "✗ KOORM_DRIVE_REMOTE 미설정 (예: HeaxDrive:KooRemapper/dist)"; exit 1; }
  REMOTE="(KOORM_DRIVE_REMOTE 미설정)"
fi
REMOTE="${REMOTE%/}"
RETAIN="${KOORM_DRIVE_RETAIN:-3}"

if [ "$DO_BUILD" = "1" ]; then
  echo "→ compat 바이너리 빌드 (debian:12 빌더, glibc≤2.36)"
  bash scripts/build_linux_compat.sh
  echo "→ 프론트 듀얼 빌드 (standalone + portal)"
  bash platform/infra/scripts/build-frontend.sh
  echo "→ cli.sif 빌드"
  bash platform/infra/scripts/build-cli.sh || echo "  ⚠ cli.sif 빌드 실패(비치명) — 배치잡만 영향"
fi

BIN="platform/backend/bin/KooRemapper"
DIST="platform/frontend/dist/index.html"
APPT_CLI_SIF="platform/infra/apptainer/cli.sif"
[ -f "$BIN" ] || { echo "✗ $BIN 없음 — --build 로 먼저 빌드하라"; exit 1; }
[ -f "$DIST" ] || { echo "✗ $DIST 없음 — --build 로 먼저 빌드하라"; exit 1; }

# 포털 배포용 index 가드 — index.portal.html 없으면 포털 서브패스에서 자산 404.
if [ ! -f platform/frontend/dist/index.portal.html ] && [ "${KOORM_DIST_ALLOW_NO_PORTAL:-0}" != "1" ]; then
  echo "✗ dist/index.portal.html 없음 — 포털(/apps/kooremapper/) 서브패스 자산이 깨진다."
  echo "  재빌드: bash platform/infra/scripts/build-frontend.sh (듀얼 빌드)"
  echo "  (의도적으로 standalone 만 배포하려면 KOORM_DIST_ALLOW_NO_PORTAL=1)"
  exit 1
fi

# ── glibc 관문 ────────────────────────────────────────────────────────────
# ⚠ 여기서 막지 않으면 아무도 막지 않는다. 09-24 에 다른 세션이 호스트 cmake 로 빌드해
# 이 자리의 바이너리가 GLIBC_2.38 을 요구하고 있었다 — 그대로 게시했으면 폐쇄망 운영에
# **실행 자체가 안 되는** 바이너리가 나갔다. 예전 구현은 값을 BUILD_INFO 에 적기만 했다.
#
# objdump 미설치(127)나 GLIBC 심볼 없는 바이너리면 grep 이 1 을 돌려주고, pipefail 이 그 값을
# 파이프라인 종료코드로 올려 set -e 가 여기서 스크립트를 아무 말 없이 끝냈다(폐쇄망 = binutils 없음).
# 종료코드를 삼켜 빈 값으로 흘리고, '알 수 없음' 을 **등급으로** 다룬다(커밋 b7e6bea 의 의도).
BIN_GLIBC="$(objdump -T "$BIN" 2>/dev/null | grep -oE 'GLIBC_[0-9.]+' | sort -uV | tail -1 || true)"
_bg="${BIN_GLIBC#GLIBC_}"
if [ -z "$_bg" ]; then
  if [ "$ALLOW_UNKNOWN_GLIBC" = "1" ]; then
    echo "  ⚠ glibc 요구를 확인할 수 없다(objdump 없음 또는 GLIBC 심볼 없음) — --allow-unknown-glibc 로 넘어간다"
  else
    echo "✗ 바이너리의 glibc 요구를 확인할 수 없다 — objdump(binutils)가 없거나 GLIBC 심볼이 없다."
    echo "  확인 못 한 것을 게시하지 않는다. binutils 를 깔거나, 알고 넘기려면 --allow-unknown-glibc."
    exit 1
  fi
elif ! glibc_le "$_bg" "$MAX_GLIBC"; then
  echo "✗ 이 바이너리는 GLIBC_$_bg 를 요구한다 — 실사용 컨테이너 상한은 $MAX_GLIBC 다."
  echo "  그대로 게시하면 SmartTwinPreprocessor.sif(2.35)에서 실행 자체가 안 된다."
  echo "  고치는 법: bash scripts/build_linux_compat.sh   (debian:12 빌더)"
  exit 1
else
  echo "  · glibc 요구 GLIBC_$_bg <= $MAX_GLIBC ✓"
fi

# ── 게시물 내부 정합 관문 ──────────────────────────────────────────────────
# ⚠ `cli.sif` 는 바이너리를 **안에 굽는다**(`cli.def` 의 `%files`). 그런데 `--build` 없이
# 게시하면 아무도 그것을 다시 굽지 않는다. 실제로 09-21 에 구운 cli.sif 가 그 뒤 모든
# 게시본에 실려 나갔다 — 게시물 안에서 `koorm-bin.tar.gz` 의 바이너리와 `cli.sif` 안의
# 바이너리가 **서로 달랐다.** 받는 쪽은 그것을 알 방법이 없다.
#
# 여기서 둘이 같은지 본다. apptainer 가 없는 호스트에서는 조용히 넘어간다(glibc 관문과 같은 규율).
if [ -f "$APPT_CLI_SIF" ] && command -v apptainer >/dev/null 2>&1; then
  _cli_md5="$(apptainer exec "$APPT_CLI_SIF" md5sum /opt/kooremapper/bin/KooRemapper 2>/dev/null \
              | cut -d' ' -f1 || true)"
  _bin_md5="$(md5sum "$BIN" | cut -d' ' -f1)"
  if [ -n "$_cli_md5" ] && [ "$_cli_md5" != "$_bin_md5" ]; then
    echo "✗ cli.sif 안의 바이너리가 게시할 바이너리와 다르다."
    echo "    cli.sif : $_cli_md5"
    echo "    $BIN : $_bin_md5"
    echo "  이대로 게시하면 배치/HPC 잡은 **옛 바이너리**를 쓴다(받는 쪽은 알 수 없다)."
    echo "  고치는 법: bash platform/infra/scripts/build-cli.sh"
    exit 1
  fi
  [ -n "$_cli_md5" ] && echo "  · cli.sif 안 바이너리가 게시본과 같다 ✓"
fi

TS="$(date -u +%Y%m%d-%H%M%SZ)"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT

echo "  · binary + gmsh 번들 → koorm-bin.tar.gz"
# -h(심볼릭 링크 역참조)가 핵심이다. bin/gmsh/gmsh.exe 는 dist/gmsh/gmsh(87MB)를 가리키는
# 링크인데, -h 가 없으면 tar 가 '링크 자체'만 담는다. 받는 쪽엔 dist/gmsh 가 없으므로
# 깨진 링크가 풀리고, meshfix 는 영영 못 쓴다 — 주석은 'gmsh 번들'이라 적혀 있는데 실제로는
# 한 번도 실려 간 적이 없었다(cae00 이 매 배포마다 'gmsh not linked' 를 찍었다).
# BUILD_INFO.txt 는 제외한다 — 그것은 스테이지에 **따로** 올라가고 받는 쪽이 bin/ 에 내려놓는다.
# 빼지 않으면 앞선 반입으로 bin/ 에 남은 **옛 것**이 tar 에 실려, 풀린 뒤 덮어쓰기 순서에 따라
# 어느 쪽이 남을지 헷갈린다.
tar -C platform/backend --exclude=bin/BUILD_INFO.txt -chzf "$STAGE/koorm-bin.tar.gz" bin
echo "  · frontend/dist → koorm-frontend-dist.tar.gz"
tar -C platform/frontend -czf "$STAGE/koorm-frontend-dist.tar.gz" dist
# 제3자 고지와 라이선스 원문(2026-12-04 · 사용자 결정 「고지 파일을 넣는다」) — 바이너리의 TetGen · bin/gmsh · 화면 묶음 · SIF 에 든 것.
# 고지는 판 안에서 바로 읽히게 낱 파일로도 둔다(SHA256SUMS 가 ./* 를 세므로 폴더는 묶어서)
echo "  · 제3자 고지 → THIRD_PARTY_NOTICES.md · koorm-licenses.tar.gz"
cp THIRD_PARTY_NOTICES.md "$STAGE/"
# 이 리포의 MIT 원문(LICENSE — 2026-12-05 · 사용자 결정 「squall321」)도 같은 묶음에 — 없으면 tar 가 실패해 올리지 않는다(set -e)
tar -czf "$STAGE/koorm-licenses.tar.gz" THIRD_PARTY_NOTICES.md LICENSE licenses third_party/tetgen/LICENSE
# 서비스 SIF(postgres/api/mcp/nginx) + cli.sif — 오프라인 prod 가 build.sh 없이 뜨도록
# (build.sh 는 멱등이라 SIF 존재 시 스킵). 있는 것만 올린다.
shopt -s nullglob
for s in platform/infra/apptainer/*.sif; do
  # builder.sif 는 **빌드 전용**(debian:12 툴체인, 171MB)이라 prod 가 쓸 일이 없다. glob 이 그것까지
  # 집어 가서 매 배포마다 폐쇄망 회선으로 171MB 가 헛나갔다(보관 3판이면 500MB). 위 주석이 적은
  # 의도('서비스 SIF + cli.sif')대로 걸러낸다.
  case "$(basename "$s")" in builder.sif) echo "  · builder.sif 제외(빌드 전용)"; continue ;; esac
  cp "$s" "$STAGE/"; echo "  · $(basename "$s") 포함"
done
shopt -u nullglob
echo "  · BUILD_INFO.txt (소스 커밋·바이너리 해시·빌드 방법)"
# 네 곳의 바이너리가 모두 'version 1.8.0' 만 찍어 운영에서 출처를 구분할 수 없었다.
# CMakeLists/C++ 은 건드리지 않고(윈도 빌드 영향) 여기서 git 으로 알아내 같이 올린다.
git_or() { git "$@" 2>/dev/null || true; }
GIT_SHA="$(git_or rev-parse HEAD)"
GIT_SUBJ="$(git_or log -1 --pretty=%s)"
GIT_BRANCH="$(git_or rev-parse --abbrev-ref HEAD)"
if [ "$GIT_BRANCH" = "HEAD" ]; then GIT_BRANCH="(detached HEAD)"; fi
# `--dirty` 는 **추적하는 파일 전부**를 본다 — 이 리포는 툴 상태(.bkit/)가 추적되어 늘 바뀌므로 소스가 깨끗해도 `-dirty` 가 붙었다
# (11-11 운영 KR-24). 소스 판정에서 .bkit/ 를 빼고, 빼고도 바뀐 것이 있을 때만 `-dirty` 를 붙인다.
GIT_DESCRIBE="$(git_or describe --tags --always)"
if [ -n "$GIT_DESCRIBE" ] && ! git diff --quiet HEAD -- . ':(exclude).bkit' 2>/dev/null; then GIT_DESCRIBE="${GIT_DESCRIBE}-dirty"; fi
GIT_REMOTE="$(git_or config --get remote.origin.url)"
# `dirty` 만 적으면 읽는 쪽이 **무엇이** 더러운지 모른다. 실제로 이 리포의 더러움은 대부분
# 툴 상태(.bkit/)나 임시 폴더라 소스와 무관한데, 그것을 구분할 방법이 없으면 게시본을 의심하게
# 된다. 어느 갈래가 더러운지 두 단계까지 적는다(소스가 섞였는지가 한눈에 보인다).
# 셋으로 가른다 — 추적하는 소스의 변경(빌드에 들 수 있다) · 툴 상태 .bkit/(빌드와 무관) · 추적 안 하는 파일(빌드는 추적 소스만 쓴다 —
# platform/infra 의 *.sif.bak-* 같은 백업이 여기 든다). `dirty` 는 첫째가 있을 때만이다(11-11 KR-24).
_PORC="$(git_or status --porcelain)"
_paths() { awk '{ print $NF }' | cut -d/ -f1-2 | sort -u | head -8 | paste -sd' ' -; }
# ⚠ 갈래 하나가 비면 grep 이 1 을 돌려 pipefail · set -e 로 스크립트가 아무 말 없이 죽었다(11-11 KR-24 고침 직후 — 소스가 깨끗한
#   트리에서 게시가 BUILD_INFO 앞에서 멈췄다). 빈 갈래는 정상이라 `|| true` 로 끊는다.
_SRC_DIRT="$(printf '%s\n' "$_PORC" | grep -v '^??' | grep -v ' \.bkit/' | grep -v '^$' | _paths || true)"
_TOOL_DIRT="$(printf '%s\n' "$_PORC" | grep ' \.bkit/' | _paths || true)"
_UNTRACKED="$(printf '%s\n' "$_PORC" | grep '^??' | grep -v ' \.bkit/' | _paths || true)"
if [ -n "$_SRC_DIRT" ]; then GIT_STATE="dirty — $_SRC_DIRT"; else GIT_STATE="clean"; fi
[ -n "$_TOOL_DIRT" ] && GIT_STATE="$GIT_STATE · 툴 상태(빌드와 무관): $_TOOL_DIRT"
[ -n "$_UNTRACKED" ] && GIT_STATE="$GIT_STATE · 추적 안 하는 파일(빌드에 안 든다): $_UNTRACKED"

BIN_MD5="$(md5sum "$BIN" | cut -d' ' -f1)"
BIN_SHA="$(sha256sum "$BIN" | cut -d' ' -f1)"
BIN_SIZE="$(stat -c %s "$BIN")"
BIN_MTIME="$(date -u -d "@$(stat -c %Y "$BIN")" +%Y-%m-%dT%H:%M:%SZ)"
COMPAT_OUT="build/linux-compat/bin/KooRemapper"
if [ "$DO_BUILD" = "1" ]; then
  BUILD_METHOD="scripts/build_linux_compat.sh (이 실행의 --build)"
elif [ -f "$COMPAT_OUT" ] && [ "$(md5sum "$COMPAT_OUT" | cut -d' ' -f1)" = "$BIN_MD5" ]; then
  BUILD_METHOD="scripts/build_linux_compat.sh (앞선 실행 — $COMPAT_OUT 와 동일)"
else
  BUILD_METHOD="알 수 없음 (사전 빌드 산출물 — build_linux_compat.sh 산출물과 일치하지 않음)"
fi

cat > "$STAGE/BUILD_INFO.txt" <<EOF
KooRemapper 배포 아티팩트 빌드 정보
published_utc : $(date -u +%Y-%m-%dT%H:%M:%SZ)
stage         : dist-$TS

[source]
commit        : ${GIT_SHA:-알 수 없음}
subject       : ${GIT_SUBJ:-알 수 없음}
branch        : ${GIT_BRANCH:-알 수 없음}
describe      : ${GIT_DESCRIBE:-알 수 없음}
remote        : ${GIT_REMOTE:-알 수 없음}
worktree      : $GIT_STATE

[binary] $BIN
size          : $BIN_SIZE bytes
mtime_utc     : $BIN_MTIME
md5           : $BIN_MD5
sha256        : $BIN_SHA
glibc_max     : ${BIN_GLIBC:-알 수 없음 (objdump 없음 또는 GLIBC 심볼 없음)} (실사용 상한: <= GLIBC_$MAX_GLIBC — SmartTwinPreprocessor.sif 기준)
build_method  : $BUILD_METHOD
EOF

( cd "$STAGE" && sha256sum ./* > SHA256SUMS )

DEST="$REMOTE/dist-$TS"
if [ "$DRY_RUN" = "1" ]; then
  echo "→ --dry-run: 업로드하지 않는다. 올라갈 내용은 아래와 같다 (대상이었다면 $DEST)"
  ls -l "$STAGE"
  echo "----- BUILD_INFO.txt -----"
  cat "$STAGE/BUILD_INFO.txt"
  echo "----- SHA256SUMS -----"
  cat "$STAGE/SHA256SUMS"
  exit 0
fi
echo "→ publish: $DEST"
rclone copy --progress "$STAGE/" "$DEST/"
rclone copy --progress "$STAGE/" "$REMOTE/latest/"   # prod 는 latest/ 를 먼저 본다

# 오래된 dist-* 정리 (최근 RETAIN 개 유지)
mapfile -t OLD < <(rclone lsf --dirs-only "$REMOTE/" 2>/dev/null | sed 's#/$##' | grep -E '^dist-' | sort | head -n -"$RETAIN")
for d in "${OLD[@]:-}"; do [ -n "$d" ] && { rclone purge "$REMOTE/$d" 2>/dev/null && echo "  · 정리: $d"; }; done

# ★게시한 박스 **자기 자신**에도 BUILD_INFO 를 내려놓는다.
#
# ⚠ 2026-10-11 실측 — 게시 직후 이 박스의 `/api/health` 가 `revision` 을 **10-06 커밋**으로,
#   `published_utc` 를 10-06 으로 내놓았다. 바이너리는 방금 구운 것인데 그 옆 BUILD_INFO 가
#   지난 **반입분**이었다. 받는 쪽(`dist-from-drive.sh`)만 bin/ 에 내려놓게 되어 있어서,
#   **게시하는 박스는 영원히 뒤처진 BUILD_INFO 를 들고 서비스한다.**
#   `revision_matches_binary=False` 로 어긋남 자체는 드러나지만, 그때 보이는 revision 은
#   거짓이고 "지금 무엇이 도는가" 를 물을 곳이 없어진다 — BUILD_INFO 를 둔 목적 그 자체다.
#   게시 박스도 서비스 박스다(여기 dev 가 :8700 을 띄운다). 같은 파일을 같은 자리에 둔다.
if [ -f "$STAGE/BUILD_INFO.txt" ]; then
  mkdir -p platform/backend/bin
  if [ -f platform/backend/bin/BUILD_INFO.txt ] && \
     cmp -s "$STAGE/BUILD_INFO.txt" platform/backend/bin/BUILD_INFO.txt; then
    echo "  · BUILD_INFO.txt 같음 — 그대로"
  else
    # cp -p 로 mtime 을 보존한다 — 포털 update-all 의 재기동 판정 지문이 이름·크기·mtime 이다.
    cp -p "$STAGE/BUILD_INFO.txt" platform/backend/bin/BUILD_INFO.txt \
      && echo "  ✓ BUILD_INFO.txt 를 이 박스 bin/ 에도 설치 (health 의 revision 이 실물과 맞는다)" \
      || echo "  ⚠ BUILD_INFO.txt 로컬 설치 실패 — 이 박스의 /api/health 는 옛 revision 을 말한다" >&2
  fi
fi

echo "✓ publish 완료 ($TS). prod: bash platform/infra/scripts/dist-from-drive.sh"
