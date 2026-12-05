# 서버 글 말투 시험 — 백엔드(app/**)가 지어 응답에 싣는 한국어 글과 MCP get_guide 의 글도 합쇼체(설명 -ㅂ니다 · 지시 -십시오)인지 잰다
"""사용자 결정 12-05 「둘 다 맞춘다」 — 우리가 쓴 글이면 화면 · 서버 가리지 않고 지시는 -십시오, 설명은 -ㅂ니다.

- 규칙은 한 벌이다 — `platform/frontend/src/tone.rules.json`(끝맺음 정규식 · 거를 목록 · 표본 표 · 서술 꼴 지시 막기). 콘솔 말투 시험
  (`platform/frontend/src/tone.test.ts`)과 이 시험이 같은 파일을 읽고 같은 표본 표를 돌린다 — 두 정규식 엔진(JS · 파이썬)이 같은 답을 내야
  초록이다.
- 재는 글 — `app/**/*.py` 의 한글이 든 글자열 상수 모두(f-string 은 조각마다)와 MCP `get_guide` 가 짓는 글. 콘솔은 실패 봉투의 message ·
  errors 와 응답의 note · detail · why 따위를 글자 그대로 띄운다.
- 구조로 거르는 갈래는 셋뿐이다(`skipped_as`) — docstring · 혼자 선 글자열(주석) / 로그 호출의 인자 / OpenAPI · CLI 설명 인자
  (`Query(description=…)` 따위 — 문서지 응답 글이 아니다).
- 그 밖에 그대로 둬야 하는 글(바이너리 출력을 찾는 글 · 인용 …)은 `KEPT` 에 까닭과 함께 적는다. 목록에 없는 해라체 · 해요체는 빨강이다 —
  조용히 빠지지 않는다. 읽은 글 수의 아래 한도도 건다(읽는 자리가 깨지면 0 개를 읽고 초록이 된다).
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RULES_FILE = ROOT / "platform" / "frontend" / "src" / "tone.rules.json"
APP = ROOT / "platform" / "backend" / "app"
MCP_SERVER = ROOT / "platform" / "mcp_server" / "server.py"

TONE = json.loads(RULES_FILE.read_text(encoding="utf-8"))
HANGUL = re.compile(r"[가-힣]")
RULES = [(r["kind"], re.compile(r["re"].replace("{END}", TONE["end"]))) for r in TONE["rules"]]
NOT_AN_ENDING = [re.compile(n["re"]) for n in TONE["not_an_ending"]]

INSTR = TONE["instruction"]


def _phrase(s: str) -> re.Pattern:
    """구절의 빈칸은 줄바꿈을 건너 맞춘다(tone.test.ts 의 phrase 와 같다)."""
    return re.compile(r"\s+".join(re.escape(w) for w in s.split(" ")))


INSTR_VERB = re.compile(INSTR["re"].replace("{VERBS}", "|".join(INSTR["verbs"])).replace("{END}", TONE["end"]))
INSTR_ALLOW = [_phrase(a["has"]) for a in INSTR["allow"]]
INSTR_WAS = [(w, _phrase(w)) for w in INSTR["was"]]


def tone_problems(text: str) -> list[list[str]]:
    """글 하나의 해라체 · 해요체 끝맺음 [갈래, 낱말] — 규칙 차례대로. 거를 목록에 걸린 낱말은 뺀다(tone.test.ts 의 toneProblems)."""
    if not HANGUL.search(text):
        return []
    return [[kind, m.group(0)] for kind, rx in RULES for m in rx.finditer(text)
            if not any(n.search(m.group(0)) for n in NOT_AN_ENDING)]


def instruction_problems(text: str) -> list[str]:
    """글 하나의 서술 꼴 지시 — 손 동사가 「-ㅂ니다」 로 끝맺음 자리에 선 낱말(글 차례) · 되돌림 금지 표의 옛 마디(표 차례)."""
    t = text
    for a in INSTR_ALLOW:
        t = a.sub("_", t)
    return [m.group(0) for m in INSTR_VERB.finditer(t)] + [w for w, rx in INSTR_WAS if rx.search(t)]


# ── 재는 글 뽑기 ──────────────────────────────────────────────────────────────────────────────────────────────────────────
LOG_NAMES = {"logger", "log", "logging", "_log", "_logger"}
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}
DOC_KEYWORDS = {"description", "summary", "title", "help"}
DOC_CALLEES = {"Query", "Path", "Body", "Header", "Cookie", "Form", "File", "Field", "ArgumentParser", "add_argument"}


def _name(node: ast.AST) -> str:
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""


def skipped_as(node: ast.Constant, parent: dict[ast.AST, ast.AST], docstrings: set[ast.AST]) -> str | None:
    """구조로 거르는 갈래의 이름 — 재는 글이면 None. 가장 가까운 호출 하나만 본다(글자열 메서드 `"…".format(…)` 은 건너 올라간다)."""
    if node in docstrings:
        return "docstring"
    child: ast.AST = node
    while child in parent:
        up = parent[child]
        if isinstance(up, ast.Expr) and child is node:
            return "혼자 선 글자열"
        if isinstance(up, ast.Call) and child is not up.func:
            callee = up.func
            if isinstance(callee, ast.Attribute) and callee.attr in LOG_METHODS and _name(callee.value) in LOG_NAMES:
                return "로그"
            if isinstance(child, ast.keyword) and child.arg in DOC_KEYWORDS and _name(callee) in DOC_CALLEES:
                return "설명 인자"
            return None
        if isinstance(up, ast.stmt):
            return None
        child = up
    return None


def _in_source_order(node: ast.AST):
    yield node
    for child in ast.iter_child_nodes(node):
        yield from _in_source_order(child)


def scan(tree: ast.AST, *, within: str | None = None):
    """한글이 든 글자열 상수를 소스 차례로 낸다 — (노드, 구조로 거른 갈래의 이름 · 재는 글이면 None). within 은 그 이름의 함수 몸 안만."""
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    docstrings = {n.body[0].value for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
                  and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)
                  and isinstance(n.body[0].value.value, str)}
    roots = [tree] if within is None else [n for n in ast.walk(tree)
                                           if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == within]
    for root in roots:
        for n in _in_source_order(root):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and HANGUL.search(n.value):
                yield n, skipped_as(n, parent, docstrings)


def texts_of(tree: ast.AST, *, within: str | None = None) -> tuple[list[tuple[int, str]], dict[str, int]]:
    """소스 하나의 재는 글 [(줄, 글)](소스 차례)과 구조로 거른 수 {갈래: 수}."""
    kept: list[tuple[int, str]] = []
    skipped: dict[str, int] = {}
    for n, why in scan(tree, within=within):
        if why is None:
            kept.append((n.lineno, n.value))
        else:
            skipped[why] = skipped.get(why, 0) + 1
    return kept, skipped


def server_texts() -> tuple[list[tuple[str, int, str]], dict[str, int], int]:
    """재는 글 모두 [(자리, 줄, 글)] · 구조로 거른 수 · 읽은 app 파일 수. 자리는 app 기준 경로, get_guide 는 `mcp_server/server.py`."""
    out: list[tuple[str, int, str]] = []
    skipped: dict[str, int] = {}
    files = sorted(APP.rglob("*.py"))
    for path in files:
        kept, skip = texts_of(ast.parse(path.read_text(encoding="utf-8")))
        out += [(path.relative_to(APP).as_posix(), line, text) for line, text in kept]
        for k, v in skip.items():
            skipped[k] = skipped.get(k, 0) + v
    kept, _ = texts_of(ast.parse(MCP_SERVER.read_text(encoding="utf-8")), within="get_guide")
    out += [("mcp_server/server.py", line, text) for line, text in kept]
    return out, skipped, len(files)


# 그대로 두는 글 — (자리, 걸린 낱말, 그 글의 한 토막) → 까닭. 목록에 없는 해라체 · 해요체는 빨강이고, 아무 글에도 안 맞는 줄도 빨강이다.
KEPT: dict[tuple[str, str, str], str] = {
}

# 아직 합쇼체로 옮기지 않은 파일(모듈 묶음마다 커밋하면서 줄인다 — 다 옮기면 이 칸을 없앤다). 여기 든 파일은 빨강을 미루되, 걸린 글이
# 하나도 없는데 남아 있으면 빨강이다(옮긴 파일을 빼먹지 않게).
PENDING: set[str] = {
    "main.py", "mcp_server/server.py", "modules/auto/drop.py", "modules/auto/services.py", "modules/campaigns/analysis_routes.py",
    "modules/campaigns/bundles.py", "modules/campaigns/routes.py", "modules/campaigns/services.py", "modules/changes/routes.py",
    "modules/changes/services.py", "modules/corpus/services.py", "modules/jobs/routes.py", "modules/ontology/routes.py",
    "modules/ontology/services.py", "modules/operations/routes.py", "modules/recipes/services.py", "modules/reports/bridges.py",
    "modules/reports/routes.py", "modules/reports/services.py", "modules/sessions/part_title.py", "modules/sessions/routes.py",
    "modules/sessions/services.py", "modules/system/routes.py", "modules/users/routes.py", "recipes/check.py", "recipes/recipe_kit.py",
    "recipes/sandbox.py", "recipes/sandbox_main.py", "reports/bundle.py", "reports/cad_bundle.py", "reports/datahub.py",
    "reports/onto_package.py", "reports/parser.py", "reports/render_result.py", "reports/scenario.py", "runner/gmsh_probe.py",
    "runner/kooslurm_client.py", "runner/newline_audit.py", "runner/ontology_def.py", "runner/section_view.py", "runner/sp_core.py",
    "runner/stcx_client.py", "runner/surfmesh.py", "shared/auth.py", "shared/diagnostics.py", "shared/errors.py", "shared/features.py",
    "shared/part_search.py", "shared/ratelimit.py", "worker/plm_sync.py", "worker/postprocess_return.py", "worker/runner_loop.py",
}


def _problems() -> tuple[list[str], list[str], set[tuple[str, str, str]]]:
    """(지금 빨강인 줄, 미룬 파일의 줄, 쓰인 KEPT 열쇠)."""
    bad: list[str] = []
    later: list[str] = []
    used: set[tuple[str, str, str]] = set()
    for at, line, text in server_texts()[0]:
        for kind, word in tone_problems(text):
            keys = [k for k in KEPT if k[0] == at and k[1] == word and k[2] in text]
            if keys:
                used.update(keys)
                continue
            (later if at in PENDING else bad).append(f"{at}:{line} {kind} 「{word}」 — {' '.join(text.split())[:80]}")
    return bad, later, used


def test_rules_split_endings_like_the_console():
    """표본 표(글 → 걸리는 끝맺음)를 파이썬 정규식으로도 돌린다 — tone.test.ts 의 「규칙이 끝맺음을 가른다」 와 같은 표 · 같은 기대."""
    assert len(RULES) == 4
    assert len(TONE["samples"]) > 15
    for s in TONE["samples"]:
        assert tone_problems(s["text"]) == s["problems"], s["text"]


def test_instruction_rules_like_the_console():
    """서술 꼴 지시 표본 표도 같은 답이어야 한다 — tone.test.ts 의 「서술 꼴 지시를 가른다」."""
    assert len(INSTR["verbs"]) == 15
    assert len(INSTR["samples"]) > 15
    for s in INSTR["samples"]:
        assert instruction_problems(s["text"]) == s["problems"], s["text"]


def test_extraction_reads_response_texts_not_docs_or_logs():
    src = (
        '"""모듈 설명이다"""\n'
        'import logging\n'
        'logger = logging.getLogger(__name__)\n'
        'def f(x, q=Query(None, description="거를 낱말이다")):\n'
        '    """함수 설명이다"""\n'
        '    "혼자 선 글이다"\n'
        '    logger.warning("로그 글이다 %s", x)\n'
        '    logger.info("로그 {} 글이다".format(x))\n'
        '    note = {"note": f"{x}개를 옮겼다 — 나머지는 {x}개다"}\n'
        '    if not x:\n'
        '        raise HTTPException(404, "파일이 없다")\n'
        '    return fail("꼴이 {} 틀렸다".format(x), detail=("앞 줄이다 "\n'
        '                "뒷줄이다"))\n'
    )
    kept, skipped = texts_of(ast.parse(src))
    assert [t for _, t in kept] == ["개를 옮겼다 — 나머지는 ", "개다", "파일이 없다", "꼴이 {} 틀렸다", "앞 줄이다 뒷줄이다"]
    assert skipped == {"docstring": 2, "설명 인자": 1, "혼자 선 글자열": 1, "로그": 2}
    assert [w for _, t in kept for _, w in tone_problems(t)] == ["옮겼다", "개다", "없다", "틀렸다", "뒷줄이다"]
    inner, _ = texts_of(ast.parse(src + 'def g():\n    """안 읽는다"""\n    return "여기만 읽는다"\n'), within="g")
    assert [t for _, t in inner] == ["여기만 읽는다"]


def test_server_texts_are_hapsyo():
    texts, skipped, n_files = server_texts()
    # 읽는 자리가 깨지면 0 개를 읽고 초록이 된다 — 파일 · 글 · 길잡이 글의 아래 한도
    assert n_files > 100
    assert len(texts) > 1300
    assert sum(1 for at, _, _ in texts if at == "mcp_server/server.py") >= 3
    assert set(skipped) <= {"docstring", "혼자 선 글자열", "로그", "설명 인자"}, skipped
    bad, later, used = _problems()
    assert not bad, "합쇼체로 고친다(설명 「-습니다」 · 지시 「-십시오」 — 그대로 둬야 하는 글이면 KEPT 에 까닭과 함께)\n" + "\n".join(bad)
    stale = sorted(set(KEPT) - used)
    assert not stale, f"KEPT 에 아무 글에도 안 맞는 줄이 있다 — 지운다\n{stale}"
    for key, why in KEPT.items():
        assert len(why) > 5, key
    done = sorted(f for f in PENDING if not any(row.startswith(f + ":") for row in later))
    assert not done, f"PENDING 에서 뺀다(걸린 글이 없다)\n{done}"


def test_server_texts_have_no_declarative_instructions():
    bad = [f"{at}:{line} 「{p}」 — {' '.join(text.split())[:80]}"
           for at, line, text in server_texts()[0] if at not in PENDING for p in instruction_problems(text)]
    assert not bad, ("사용자가 할 일이면 「-십시오」 로 고친다(설명이면 tone.rules.json 의 instruction.allow 에 구절과 까닭을 적는다)\n"
                     + "\n".join(bad))
