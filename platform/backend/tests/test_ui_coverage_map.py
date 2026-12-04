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
