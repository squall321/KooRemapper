# 받아 둔 바깥 리포(external/ — StandardPlatform submodule)를 런타임이 import 하지 않는다는 구조 시험
"""왜 — `external/StandardPlatform` 은 **읽는 참고본**이다
(`docs/01-plan/features/ontology-graft.plan.md` §2). 옮긴 코드는 DynaForge 파일이 되고 출처를
머리 주석에 단다. 런타임이 submodule 을 import 하면 ① 배포가 submodule 을 안 받는 순간 앱이
죽고(Drive 아티팩트 경로는 submodule 을 안 가져온다) ② 그쪽 커밋을 올리는 것만으로 우리 동작이
바뀐다. 출처 주석에 이름이 나오는 것은 괜찮다 — 보는 것은 **import 와 `sys.path`** 다.

★StepForge `tests/test_external_boundary.py` 와 같은 규율이다(그쪽은 `app`·`core`·`scripts`·
`fixtures`). 두 쌍둥이가 같은 참고본을 받으므로 경계도 같은 모양으로 지킨다.

**훑는 대상은 `git ls-files` 다** — `rglob` 은 `platform/backend/.venv`·`mcp_server/venv` 를
걸어 들어가 느리고, 거기 있는 남의 코드까지 우리 것으로 센다. 추적되는 것이 곧 우리 코드다.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ("platform", "tools", "scripts", "materials")
BANNED = ("external", "StandardPlatform", "standardplatform")


def _py_files():
    # `--cached --others --exclude-standard` — 추적된 것 **과** 아직 add 안 한 것 둘 다.
    # ★`--cached` 만 쓰면 방금 쓴 파일을 안 보므로, 위반을 심어도 초록이다(실측으로 걸렸다).
    # `--exclude-standard` 가 `.gitignore` 를 존중하므로 `.venv`·`venv` 는 안 걸어 들어간다.
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "--others",
                          "--exclude-standard", "*.py"],
                         capture_output=True, text=True, check=True).stdout.split()
    for rel in sorted(out):
        parts = Path(rel).parts
        if parts[0] not in RUNTIME:
            continue
        if "tests" in parts:        # 시험은 나쁜 꼴을 **문자열로** 들고 있어야 한다
            continue
        yield ROOT / rel


def _bad_import(node: ast.AST) -> str | None:
    names = []
    if isinstance(node, ast.Import):
        names = [a.name for a in node.names]
    elif isinstance(node, ast.ImportFrom) and node.module:
        names = [node.module]
    for n in names:
        if n.split(".")[0] in BANNED:
            return n
    return None


def _bad_path_call(node: ast.AST) -> str | None:
    """`sys.path.insert/append(...)` 의 인자에 external 이 들어가면 — 경로로 우회한 import."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    f = node.func
    if f.attr not in ("insert", "append") or ast.unparse(f.value) != "sys.path":
        return None
    text = " ".join(ast.unparse(a) for a in node.args)
    return text if any(b in text for b in BANNED) else None


def test_runtime_never_imports_the_external_reference_repo() -> None:
    found = []
    for f in _py_files():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            hit = _bad_import(node) or _bad_path_call(node)
            if hit:
                found.append(f"{f.relative_to(ROOT)}:{node.lineno} {hit}")
    assert not found, found


def test_the_guard_catches_both_ways_in() -> None:
    """판별력 — import 와 `sys.path` 우회 둘 다 잡는다(무력화 대신 같은 판별 함수에 나쁜 꼴을 넣는다)."""
    bad = ast.parse("import external.StandardPlatform\nfrom standardplatform.x import y\n"
                    "import sys\nsys.path.insert(0, 'external/StandardPlatform/backend')\n")
    hits = [h for n in ast.walk(bad) if (h := _bad_import(n) or _bad_path_call(n))]
    assert len(hits) == 3, hits
    ok = ast.parse("# 출처: StandardPlatform backend/app/modules/coreapi/kit/sp_core_pull.py@f7485c0\n"
                   "import json\n")
    assert not [n for n in ast.walk(ok) if _bad_import(n) or _bad_path_call(n)]


def test_the_scan_actually_covers_the_runtime() -> None:
    """빈 목록을 훑고 「깨끗하다」 고 말하는 것을 막는다 — 세는 관문이 0을 세면 언제나 초록이다."""
    files = list(_py_files())
    assert len(files) > 50, f"런타임 파이썬이 {len(files)}개뿐 — 훑는 범위가 깨졌다"
    assert any(f.parts[-3:][:1] == ("app",) or "platform" in f.parts for f in files)


def test_submodule_is_pinned_and_declared() -> None:
    """`.gitmodules` 에 경로·주소가 있고 gitlink 가 한 커밋에 고정돼 있다(브랜치를 따라가지 않는다)."""
    text = (ROOT / ".gitmodules").read_text(encoding="utf-8")
    assert "path = external/StandardPlatform" in text
    assert "url = https://github.com/4leaf321-nox321/StandardPlatform.git" in text
    assert "branch" not in text   # 브랜치 추적이면 `submodule update --remote` 한 번에 판이 바뀐다
    # ★StepForge 와 **같은 커밋**에 고정돼 있어야 한다 — 같은 참고본을 봐야 결이 맞는다.
    #   10-30 f7485c0(v0.4.52) → 778db2f(v0.4.67) — 받는 쪽 키트 2026-10-21 판(규칙 16 · 시험장)을 받으려고.
    #   11-03 778db2f → ab41cff(v0.4.72) — 키트 2026-11-03 판(선 반영 · 관계의 뜻, 사용자 지시 「SP 와 이어진 플랫폼은 모두 최신으로」).
    #   StepForge 도 11-03 같은 커밋으로 올렸다(그쪽 b9db3d0 · origin/main ec721ef — 서브모듈 가리킴을 확인함).
    #   11-04 ab41cff → d3b5aa1 — SP main 의 다음 커밋(자주검증 입력 svinput · ADR 0051). 코어 창구 · 키트는 그대로(diff 0).
    #   StepForge 가 먼저 올렸다(그쪽 064ec41 · origin/main d0126cd — 서브모듈 가리킴을 확인함).
    #   11-05 d3b5aa1 → ab41cff 로 되돌림 — SP main 이 강제로 ab41cff 로 돌아갔다(d3b5aa1 은 확장 갈래 ext/jvhub 로 — ls-remote 확인).
    #   main 을 따른다. StepForge 도 되돌렸다(그쪽 562e8de · origin/main 8e711c4 — 서브모듈 가리킴을 확인함).
    #   11-06 ab41cff → 1705f2c(v0.4.74) — 키트 판 그대로(2026-11-03). coreapi 는 내보내지 않는 칸 종류에 「문서」 를 더한 것뿐
    #   (DETACHED_KINDS = file · document) — 받는 쪽에는 새 칸이 오지 않을 뿐이다. StepForge origin/main 도 1705f2c(가리킴 확인).
    #   11-08 1705f2c → de5ecf5(v0.4.76 · ls-remote 로 main 끝 확인) — 키트 판 그대로(2026-11-03), coreapi 는 diff 0 — 받는 쪽에 닿는 것이 없다.
    #   이번엔 우리가 먼저 올렸고 StepForge 가 따라왔다(그쪽 1d75f40 · origin/main f1d9932 — 서브모듈 가리킴 de5ecf5 확인).
    #   11-11 de5ecf5 → e2676ad(v0.4.84 · ls-remote 로 main 끝 확인) — 키트 2026-11-06(봉투에 shapes · extra · periods · 선 참조 칸은 key).
    #   받는 쪽은 규칙 6(모르는 칸도 담는다 · 참조 칸 값은 key 로 둔다)이라 판 표시만 바꿨다. StepForge 는 7744159(v0.4.83 — 키트 · coreapi 같음)라 알렸다.
    #   11-14 e2676ad → 13e6b02(v0.4.85 · ls-remote 로 main 끝 확인) — 뜻으로 찾기 리랭크(ADR 0072). 키트 2026-11-06 그대로 · coreapi · ontology 는 diff 0
    #   — 받는 쪽에 닿는 것이 없다. main 이 포털 부탁으로 동결(bc022d9)이라 가지 corelink-int 에서 먼저 올렸다. StepForge 는 7744159 라 알렸다(11-14).
    #   StepForge 도 같은 날 따라왔다(그쪽 통합 갈래 land/b7 의 1ed5644d — 서브모듈 가리킴 13e6b02 확인 · 그쪽 main 은 동결이라 아직 7744159).
    #   11-17 13e6b02 → 068fd32(v0.4.88 · ls-remote 로 main 끝 확인) — 검토함 · 별칭 후보 · 헬스체크(ADR 0073 ~ 0076). 키트 2026-11-06 그대로 ·
    #   coreapi · ontology 는 diff 0 — 받는 쪽에 닿는 것이 없다. StepForge main 은 13e6b02(27b2132b)라 알렸다(11-17).
    #   11-20 068fd32 → 3196156(v0.4.98 · ls-remote 로 main 끝 확인) — 코어 구독 · 날짜 칸 색인 · 앞머리(ADR 0079 · 0084 ~ 0088). 키트 2026-11-06
    #   그대로(키트 폴더 diff 0). coreapi 는 바뀌었다 — 새 길 `GET /api/core/sp-definitions`(형제 SP 구독용 · 우리는 안 부른다) · 카탈로그의 최근
    #   수정 시각 질의(응답 꼴 그대로). 가져오기는 `scope` · `label_prefix` 칸을 더 받는다(우리 정의에는 없다). 받는 쪽은 그대로.
    #   StepForge main 은 38950d0(v0.4.89 · 그쪽 3404c449)이라 알렸다(11-20).
    #   11-23 3196156 → 5753257(v0.4.99 · ls-remote 로 main 끝 확인) — 동기화의 참조(ADR 0089) · 검토함 시간 상한(ADR 0073). 키트 2026-11-06
    #   그대로 · coreapi · ontology 는 diff 0 — 받는 쪽에 닿는 것이 없다. StepForge main 은 3196156(560ec255)이라 알렸다(11-23).
    #   11-25 5753257 → a6feab5(v0.4.105 · fetch 로 main 끝 확인) — 정의 관리(키 · slug 변경 · 다른 타입으로 옮기기 · 정의 제안 · 정의 점검 ·
    #   원천 삭제 표식, ADR 0090 ~ 0096) · 포털 뒤 MCP 주소. 키트 2026-11-06 그대로 · coreapi diff 0 · ontology 는 새 길 · 새 응답 꼴만 더했고
    #   정의 가져오기(importer.py)는 diff 0 — 받는 쪽에 닿는 것이 없다. StepForge 가 먼저 같은 커밋으로 올렸다(그쪽 main d7be049c — 서브모듈
    #   가리킴 a6feab5 확인).
    #   11-30 a6feab5 → f530538(v0.4.111 · fetch 로 main 끝 확인) — 키트 2026-11-06 → 2026-11-28 둘(11-27 작은 표도 전부 안 오면 정리 멈춤 ·
    #   11-28 다른 타입으로 옮긴 타입 moved_at · moved_to — 규칙 17 · alive_wins · 시험장 9단계). 받는 쪽을 맞췄다(층 1 sp_core · 0029 moved_to ·
    #   층 2 는 사용자 결정 「합침과 같게 — 알리고 사람이 옮긴다」). StepForge 와 같은 커밋으로 가기로 했다(11-30 — 층 2 뜻은 서로 다르다).
    #   StepForge 도 10-31 같은 커밋으로 올렸다(그쪽 525be5c — 확인함). 올릴 때마다 서로 알린다(리포 CLAUDE.md).
    #   12-11 f530538 → 8100cff(v0.4.119 · fetch 로 main 끝 확인) — 키트 2026-11-28 → 2026-12-06(카탈로그 `kit_version` — 공개 측이 새 키트를
    #   나눠 주면 받을 때 알린다 · 받기 · 반영 그대로). 받는 쪽은 판 표시와 알림 한 줄(UPGRADE.md B 「다음 판부터 알림을 받으려면」). coreapi 는
    #   카탈로그에 옛 이름(`previous_slugs` · `previous_keys` — ADR 0108, 판에 든다)과 열람 제한 칸 가림(ADR 0112)을 더했다 — 봉투 · 오류
    #   코드 그대로라 받는 쪽은 규칙 6 · 12 그대로다. 정의 가져오기(importer.py)는 경고만 더했다. StepForge main 은 f530538(8e8f294d)이라 알린다.
    #   12-12 8100cff → 9ba5602(v0.4.121 · ls-remote 로 main 끝 확인) — 정의 검증 · 저장한 분석 · 원천 코드 별칭 후보(ADR 0118 · 0119).
    #   키트 2026-12-06 그대로 · coreapi diff 0 — 받는 쪽에 닿는 것이 없다. 정의 가져오기(importer.py)는 사람이 검증한 타입의 뜻을 바꾸는
    #   계획에 경고만 더했다(막지 않음 — 우리 정의 시험은 칸 목록을 AST 로 읽어 그대로 통과). StepForge 는 가지 feat-d718-sp0121(9e47a64a)
    #   에서 9ba5602 로 맞추는 중이다(그쪽 main b4d407e0 은 f530538 — 8100cff 는 건너뛴다).
    #   12-14 9ba5602 → 083d498(v0.4.121 뒤 한 커밋 · fetch 로 main 끝 확인) — datasources 동기 스크립트 · 검색 화면 글 · 흔들리는 시험만.
    #   키트 2026-12-06 그대로 · coreapi · kit diff 0 — 받는 쪽에 닿는 것이 없다. StepForge main 42a72dc1 은 9ba5602 라 알린다(큰 판 착지 때).
    #   12-19 083d498 → d8c1004(v0.4.124 · fetch 로 main 끝 확인) — 데이터 규칙 · 행동/상태 흐름 · 문서 속 이름(ADR 0120 ~ 0122 · 새 표만).
    #   키트 2026-12-06 그대로 · coreapi · kit · 정의 가져오기(importer.py) diff 0 — 받는 쪽에 닿는 것이 없다. StepForge 는 083d498(D-723)이라
    #   이 물결 착지 때 알린다.
    #   12-19 d8c1004 → 7898926(v0.4.125 · fetch 로 main 끝 확인) — 네 번째 점검 고침(ADR 0123) · 키트 2026-12-06 → 2026-12-19(정의 판이
    #   바뀐 것을 알면 비운 since 를 받기 전에 저장 · 되살림으로 비운 선의 since 도 곧바로 — 규칙 8 · 12 · 시험장 10 · 11단계). 받는 쪽은
    #   이미 그렇게 한다(비우기를 새 카탈로그와 한 트랜잭션에 두고 허브를 부르기 전에 굳힌다 — plm_sync `_CommitBeforeCall`) — 판 표시와
    #   시험장 11단계. coreapi 는 `_moved_away` 가 열람 제한에 걸리는 전역 객체의 무덤을 안 보낼 뿐(봉투 · 오류 코드 그대로) · 정의
    #   가져오기(importer.py)는 상태 흐름(ADR 0121)이 걸린 칸의 여러 값 바꿈 · 종류 변경을 거절하는 길만 더했다(TOP_KEYS · 칸 목록 그대로 —
    #   우리 정의 파일에 interfaces · multi 가 없다). StepForge main 68d5d357 은 083d498 이라 알린다.
    #   12-20 7898926 → f018493(v0.4.126 · fetch 로 main 끝 확인) — SP 쪽 시험 둘(DB 정렬 · 정의 점검 상한에 기대지 않게)뿐. 키트 2026-12-19
    #   그대로 · coreapi · kit · importer diff 0 — 받는 쪽에 닿는 것이 없다.
    #   12-21 f018493 → 1cefef0(v0.4.127 뒤 시험 둘 · fetch 로 main 끝 확인) — 자동 파이프라인 연결(ADR 0124). 키트 2026-12-19 그대로 ·
    #   kit · importer diff 0. coreapi 는 `page` 의 바뀐 행 셈을 `changed_rows` 로 떼어 낸 것뿐(봉투 · 커서 · as_of · 무덤 규칙 그대로)이라
    #   받는 쪽은 그대로다. StepForge main a91db715 는 f018493 이라 알린다.
    #   12-22 1cefef0 → c7e1fc7(v0.4.128 · fetch 로 main 끝 확인) — 관리 화면 정리(ADR 0125) · 부서의 마지막 관리자 셈. 키트 2026-12-19 그대로 ·
    #   coreapi · kit · importer diff 0 — 받는 쪽에 닿는 것이 없다. StepForge 에는 이 판 착지 때 알린다.
    status = subprocess.run(["git", "-C", str(ROOT), "submodule", "status"],
                            capture_output=True, text=True, check=True).stdout
    assert "c7e1fc709063d218548f60cd1c464cfb7dfe0a40" in status, status
