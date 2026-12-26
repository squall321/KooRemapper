# MCP 도구 ↔ 콘솔 화면 대응표(platform/mcp_server/ui_coverage.json) 시험 — 새 도구는 화면 자리 · 「화면 없음(까닭)」 · 짓는 단계 가운데 하나를 적어야 초록
"""계획 docs/01-plan/features/console-ux-1203.plan.md U6 「관문」 · 사용자 결정 「자동 시험 + 대응표」.

- 도구 이름은 server.py 의 **줄 머리 `@mcp.tool(`** 에서 읽는다 — tools/regress/test_catalog_binary_parity.py 의 도구 수 셈과 같다(주석 ·
  설명 글 속의 같은 글자는 도구가 아니다). 데코레이터 뒤 첫 `def` · `async def` 가 그 도구다.
- 대응표의 ui 는 App.tsx 의 라우트(path 그대로) 또는 platform/frontend 아래 컴포넌트 경로(src/…)다. 「준비 중」 자리(ComingSoon 을 그리는
  쪽)는 화면이 아니다.
- 올리기 관문은 planned 0 — U3 ~ U5 가 끝나기 전에는 xfail 로 남은 수를 말하고, KOORM_RELEASE_GATE=1(console-gate.sh --release)이면
  엄격하게 잰다.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SERVER = ROOT / "platform" / "mcp_server" / "server.py"
MAP = ROOT / "platform" / "mcp_server" / "ui_coverage.json"
FRONT = ROOT / "platform" / "frontend"
APP = FRONT / "src" / "App.tsx"
STAGES = ("U3", "U4", "U5")
KEYS = {"ui", "note", "reason", "planned"}


def _tools() -> list[str]:
    """줄 머리 `@mcp.tool(` 마다 그 뒤 첫 def 의 이름 — 데코레이터 인자가 여러 줄이어도 센다."""
    lines = SERVER.read_text(encoding="utf-8").splitlines()
    names = []
    for i, line in enumerate(lines):
        if not line.startswith("@mcp.tool("):
            continue
        for nxt in lines[i + 1:]:
            m = re.match(r"(?:async\s+)?def\s+(\w+)\s*\(", nxt)
            if m:
                names.append(m.group(1))
                break
        else:
            pytest.fail(f"server.py {i + 1}행의 @mcp.tool( 뒤에 def 가 없다")
    return names


def _map() -> dict[str, dict]:
    return json.loads(MAP.read_text(encoding="utf-8"))["tools"]


def _routes() -> dict[str, str]:
    """App.tsx 의 라우트 path → 그 element 의 컴포넌트 이름."""
    src = APP.read_text(encoding="utf-8")
    return {m.group(1): m.group(2) for m in re.finditer(r'<Route\s+path="([^"]+)"\s+element=\{<(\w+)', src)}


def _component_file(name: str) -> Path | None:
    """App.tsx 가 `@/…` 에서 들이는 컴포넌트의 파일."""
    m = re.search(r"import\s*\{[^}]*\b" + re.escape(name) + r"\b[^}]*\}\s*from\s*'@/([^']+)'", APP.read_text(encoding="utf-8"))
    if not m:
        return None
    for ext in (".tsx", ".ts"):
        p = FRONT / "src" / (m.group(1) + ext)
        if p.is_file():
            return p
    return None


def _planned_counts(entries: dict[str, dict]) -> Counter:
    return Counter(e["planned"] for e in entries.values() if e.get("planned"))


def test_server_tool_names_are_read_like_the_parity_count():
    names = _tools()
    count = sum(1 for line in SERVER.read_text(encoding="utf-8").splitlines() if line.startswith("@mcp.tool("))
    assert len(names) == count and len(set(names)) == len(names), (len(names), count)
    assert count > 100, f"도구를 너무 적게 읽었다({count}) — 셈이 깨졌다"


def test_every_tool_is_in_the_map_and_the_map_names_only_tools():
    tools, entries = set(_tools()), _map()
    missing = sorted(tools - set(entries))
    stale = sorted(set(entries) - tools)
    assert not missing, (f"대응표에 없는 MCP 도구 {missing} — platform/mcp_server/ui_coverage.json 에 화면 자리(ui) 또는 "
                         f"화면 없음 까닭(ui null + reason) 또는 짓는 단계(ui null + planned U3 · U4 · U5)를 적는다")
    assert not stale, f"server.py 에 없는 도구가 대응표에 있다 {stale} — 지우거나 이름을 고친다"


def test_each_entry_is_exactly_one_of_screen_reason_or_planned():
    bad = []
    for name, e in _map().items():
        extra = set(e) - KEYS
        if extra or "ui" not in e:
            bad.append(f"{name}: 칸 {sorted(e)} — ui 와 note · reason · planned 만 쓴다")
        elif e["ui"] is not None:
            if not (isinstance(e["ui"], str) and e["ui"]) or "reason" in e or "planned" in e:
                bad.append(f"{name}: 화면이 있으면 ui 글 하나(+ note) — reason · planned 를 함께 쓰지 않는다")
        elif ("reason" in e) == ("planned" in e):
            bad.append(f"{name}: ui 가 null 이면 reason 이나 planned 가운데 하나만")
        elif "reason" in e and not (isinstance(e["reason"], str) and e["reason"].strip()):
            bad.append(f"{name}: reason 이 비었다")
        elif "planned" in e and e["planned"] not in STAGES:
            bad.append(f"{name}: planned {e['planned']!r} — {STAGES} 가운데 하나")
        if "note" in e and not (isinstance(e["note"], str) and e["note"].strip()):
            bad.append(f"{name}: note 가 비었다")
    assert not bad, "\n".join(bad)


def test_every_screen_place_exists():
    routes = _routes()
    assert "/sessions/:id" in routes and "/reports/:id" in routes, f"App.tsx 라우트를 못 읽었다 — {sorted(routes)}"
    bad = []
    for name, e in _map().items():
        ui = e.get("ui")
        if ui is None:
            continue
        if ui.startswith("/"):
            if ui not in routes:
                bad.append(f"{name}: 라우트 {ui} 가 App.tsx 에 없다")
                continue
            f = _component_file(routes[ui])
            if f is None:
                bad.append(f"{name}: 라우트 {ui} 의 컴포넌트 {routes[ui]} 파일을 못 찾았다")
            elif "ComingSoon" in f.read_text(encoding="utf-8"):
                bad.append(f"{name}: 라우트 {ui} 는 아직 「준비 중」 자리다 — 화면이 아니다(planned 로 적는다)")
        elif ui.startswith("src/"):
            if not (FRONT / ui).is_file():
                bad.append(f"{name}: 컴포넌트 {ui} 가 platform/frontend 아래에 없다")
        else:
            bad.append(f"{name}: ui {ui!r} — 라우트(/…)나 컴포넌트 경로(src/…)여야 한다")
    assert not bad, "\n".join(bad)


def test_release_gate_no_tool_is_still_planned():
    """올리기 관문 — 화면을 기다리는 도구가 없어야 한다. U3 ~ U5 전에는 남은 수를 말하는 xfail(KOORM_RELEASE_GATE=1 이면 엄격)."""
    counts = _planned_counts(_map())
    total = sum(counts.values())
    said = " · ".join(f"{s} {counts.get(s, 0)}" for s in STAGES)
    if total and os.environ.get("KOORM_RELEASE_GATE") != "1":
        pytest.xfail(f"화면을 기다리는 도구 {total}개({said}) — U3 ~ U5 가 끝나면 0 이어야 올린다(console-gate.sh --release 가 엄격히 잰다)")
    assert total == 0, f"화면을 기다리는 도구 {total}개({said}) — 올리기 전에 0 이어야 한다"


# 시스템 화면 「웹 · MCP 대응」 표(app/modules/system/routes.py 의 _PARITY)의 web 칸이 이 대응표와 어긋나지 않는지 — 줄마다 값으로(사용자 결정
# 12-05 밤 Q2 「표의 web 칸이 대응표와 어긋나지 않는지 보는 시험 한 항」). 줄마다 그 기능의 MCP 도구를 적는다 — 도구가 모두 화면(ui)에 이어져
# 있으면 web 은 true, 하나도 없으면 false 여야 한다(일부만이면 줄을 나눈다). MCP 도구가 없는 줄(관리자 · 웹 전용)은 None — mcp 칸이 false 인지만
# 본다. 도구 단위로 못 가르는 줄(도구는 화면이 있지만 그 줄이 말하는 칸을 콘솔이 안 보인다)은 PARITY_FIELDS — web 이 false 면 그 응답 칸
# 이름이 콘솔 소스에 하나도 없어야 하고, true 면 모두 있어야 한다(사용자 결정 12-09 Q3 「둘로 나눈다」).
PARITY_SRC = ROOT / "platform" / "backend" / "app" / "modules" / "system" / "routes.py"
PARITY_TOOLS: dict[str, list[str] | None] = {
    "세션 관리": ["create_session", "list_sessions", "get_session", "update_session", "delete_session"],
    "파일 업로드/조회/다운로드": ["upload_kfile", "list_session_files", "inspect_file", "download_result", "delete_file"],
    "오퍼레이션 카탈로그/옵션": ["list_operations", "describe_operation"],
    "오퍼레이션 실행/Job/로그/취소": ["run_operation", "get_job", "cancel_job", "list_session_jobs", "get_job_outputs"],
    "낙하/충격 리포트 인제스트/분석": ["ingest_report", "list_reports", "report_summary", "report_analytics"],
    "해석 온톨로지 보기·붙이기(리포트)": ["report_cae", "attach_cae_package"],
    "해석 온톨로지 질의(리포트를 건너)": ["find_cae_parts", "find_cae_load_paths"],
    "해석 온톨로지 코어 다리(cae → 코어 · 사람 선 확정)": ["report_cae"],
    "캠페인 묶음 적재(런 목록 · 적재 상태)": ["create_campaign", "ingest_campaign_manifest", "campaign_ingest_status", "list_campaigns",
                                       "get_campaign", "update_campaign", "delete_campaign"],
    "캠페인 런 출처 · 유효성(설정 세대 · 건강 판정)": ["campaign_provenance", "campaign_health_table", "report_health",
                                               "set_campaign_health_thresholds"],
    "캠페인 추출 완전성 · d3plot 삭제 허가(조회만)": ["campaign_deletion_clearance", "report_extraction", "set_campaign_required_extractions"],
    "보고서용 묶음(캠페인 숫자 · 그림 재료 · 판)": ["build_report_bundle", "report_bundle", "report_bundle_diff"],
    "캠페인 분석(각도 표 · 통계 · 피크 · 여유 · 구면 지도 · 자리 · 리비전 비교 · 설정 쌍)": [
        "campaign_overview", "campaign_angle_table", "campaign_angle_stats", "campaign_peak_table", "campaign_part_margin", "campaign_sphere_map",
        "campaign_site_table", "campaign_site_map", "compare_campaigns", "compare_config_pairs", "set_campaign_part_groups",
        "set_campaign_criteria", "set_campaign_sites", "import_part_map", "set_campaign_pair_rule"],
    "캠페인 핫스팟 자리(덱 좌표 · 각도 사이 되풀이)": ["campaign_hotspot_sites", "set_campaign_frame_offset"],
    "바뀐 것 목록(사건 커서 — 포털 공통 계약 R1)": ["list_changes"],
    "파트 이름(*PART 제목 바꾸기)": ["rename_session_part"],
    "내 정보(whoami)": ["whoami"],
    "시스템 상태": ["system_status", "system_capabilities"],
    "허브 기준정보 보기(온톨로지)": ["ontology_types", "ontology_find", "ontology_object"],
    "허브 받기 관리(admin)": None,
    "MCP 토큰 발급": None,
    "사용자 관리(admin)": None,
}
PARITY_FIELDS: dict[str, tuple[str, ...]] = {
    "덱 세션 판 · CAD 연결": ("deck_revision_label", "linked_cad", "revision_warning"),
}


def _parity() -> list[dict]:
    """_PARITY 를 소스에서 값으로 읽는다(백엔드 앱을 들이지 않는다 — 관문 ③ 은 시험 DB 없이 돈다)."""
    import ast
    for node in ast.parse(PARITY_SRC.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "_PARITY" for t in node.targets):
            return ast.literal_eval(node.value)
    pytest.fail("routes.py 에서 _PARITY 를 못 읽었다")


# web true 줄의 note 가 웹 화면이 없다고 말하는 꼴 — 「웹 화면은 아직 없습니다」 · 「웹 화면에는 없습니다」 · 「웹 화면이 없」 · 「웹 화면엔 없」
# (끝맺음 · 조사가 바뀌어도 잡는다 — 콘솔 검토 T3 · 12-12. 예전엔 「웹 화면은 아직 없」 하나로만 견줬다)
_NO_WEB_NOTE = re.compile(r"웹\s*화면(?:은|는|이|에는|엔|에서는)?\s*(?:아직\s*)?없")


def _console_source() -> str:
    return "\n".join(f.read_text(encoding="utf-8") for f in (FRONT / "src").rglob("*.ts*") if ".test." not in f.name)


def test_system_parity_web_column_matches_the_map():
    rows, entries, console = _parity(), _map(), _console_source()
    assert len(rows) >= 20, f"_PARITY 를 너무 적게 읽었다({len(rows)})"
    assert sorted(r["feature"] for r in rows) == sorted([*PARITY_TOOLS, *PARITY_FIELDS]), \
        "시험의 기능 표(PARITY_TOOLS · PARITY_FIELDS)와 _PARITY 의 줄이 다르다 — 줄을 더하거나 바꾸면 표도 같이"
    bad = []
    for r in rows:
        feat, note = r["feature"], r.get("note") or ""
        if r["web"] and _NO_WEB_NOTE.search(note):
            bad.append(f"{feat}: web true 인데 note 가 웹 화면이 없다고 한다 — {_NO_WEB_NOTE.search(note).group(0)!r}")
        if feat in PARITY_FIELDS:
            shown = [f for f in PARITY_FIELDS[feat] if f in console]
            if shown != (list(PARITY_FIELDS[feat]) if r["web"] else []):
                bad.append(f"{feat}: web {r['web']} 인데 콘솔 소스에 나오는 칸은 {shown} / {list(PARITY_FIELDS[feat])}")
            continue
        tools = PARITY_TOOLS[feat]
        if tools is None:
            if r["mcp"]:
                bad.append(f"{feat}: mcp 가 true 인데 도구를 적지 않았다")
            continue
        if r["mcp"] is not True:            # 도구를 적은 줄은 MCP 로 된다(콘솔 검토 T3 — 예전엔 mcp 칸을 보지 않았다)
            bad.append(f"{feat}: MCP 도구 {tools} 가 있는데 mcp 가 {r['mcp']!r} 이다")
        unknown = [t for t in tools if t not in entries]
        if unknown:
            bad.append(f"{feat}: 대응표에 없는 도구 {unknown}")
            continue
        on = [t for t in tools if entries[t].get("ui")]
        if on and len(on) < len(tools):
            bad.append(f"{feat}: 도구 일부만 화면에 있다(없는 것 {sorted(set(tools) - set(on))}) — 줄을 나눈다")
        elif r["web"] is not bool(on):
            bad.append(f"{feat}: web {r['web']} 인데 대응표는 {'화면 있음' if on else '화면 없음'}({tools})")
    assert not bad, "\n".join(bad)
