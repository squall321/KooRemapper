# 후처리 온톨로지 꾸러미(dynaforge.onto_package)를 받아들인 판의 어휘로 검사하고 캠페인 수준 행 · 선으로 바꾸는 순수 함수 — I/O 는 어휘 파일 읽기뿐
"""계약 — KooD3plotReader `docs/ontology_2026-10/package-contract.md`(초안 2). 어휘 정본 — `platform/core/ontology/dynaforge-cae.json`.
사용자 결정 10-31 — DynaForge 가 채택 · 적재 · 질의를 맡고 **(가) 캠페인 수준만 행으로** 싣는다. 계획 `docs/01-plan/features/cae-ontology-1031.plan.md`.

- 받아들인 판(`ACCEPTED`) 안의 어휘 지문이어야 하고, **그 판의 어휘로** 검사한다 — 정본 하나와만 견주면 정본을 올리는 순간 옛 판을 싣는
  배포판(늦게 바뀌는 노드 SIF 포함)의 꾸러미가 모두 막힌다. 정본을 올릴 때는 옛 바이트를 `history/` 로 옮겨 여기 남긴다.
- 짝 — 꾸러미의 `source.html.sha256` 이 리포트 원본 HTML 의 지문과 같아야 한다. 종류(scenario_kind)가 리포트 종류와 같아야 한다.
- 지어내지 않는다 — 모르는 타입 · 칸 · 관계 · 열거값, 빠진 필수값, 가리킬 곳 없는 참조가 있으면 통째로 거절한다(전부 아니면 전무).
- 저장할 수 없는 글자 — 꾸러미 어디든 글(칸 값 · 이름 · key · 경고 · 머리 칸)에 NUL 이나 짝 없는 대리 문자(U+D800 ~ U+DFFF)가 있으면 통째로
  거절한다(`_unstorable`). 행 · 선 · 요약(만든 쪽 · 짝 HTML · 경고 · 런 키)이 Postgres 로 가는데 그 글자는 거기 못 실린다 — 예전에는 검사를
  지나 쓰기에서 깨져 500 이었다(검토 rv_beta2 — 22P05 · 22P02). 칸마다가 아니라 꾸러미 통째로 보고, 다른 거절을 다 지난 꾸러미에 건다.
- 같은 관계(이름 · 양 끝이 같은 것 — 속성만 달라도 같다)가 두 번 나오면 거절한다(`duplicate_relation`, 어느 선인지 말한다). 만든 쪽
  (koo_deep_report `package.relate`)도 같은 열쇠로 두 번째를 흠으로 쳐 꾸러미를 내지 않는다 — 들어왔다면 만든 쪽 결함이다. 예전에는
  검사를 지나 본 쓰기가 선의 유일 제약에서 깨졌다(검토 2차 11-11 · 결정 11-12).
- 행으로 바꾸는 것은 `LOADED_TYPES` 뿐이다. 런 · 파트 응답의 정본은 `impact_cases`(`case_key` 가 같다), 하중 전달은 꾸러미 파일에 남는다.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

FORMAT = "dynaforge.onto_package"
FORMAT_VERSION = 1
VOCAB_DIR = Path(__file__).resolve().parents[3] / "core" / "ontology"
CANONICAL = "dynaforge-cae.json"
# 받아들인 판 — 어휘 바이트의 sha256 → 그 바이트가 든 파일(VOCAB_DIR 기준). 정본을 올리면 옛 바이트는 history/ 로 옮겨 여기 남긴다.
ACCEPTED = {
    # 0.6 — 0.5 에서 바뀐 것 셋(셸 층 극값 설명 여덟 · 파트 판정 severity 설명을 SP 도움말 200자 안으로 · 소견 고장 종류 failure_mode, 12-03)
    "2a7f61f330c82ad4c50022492dcf0b5378c954f84acc6b2a09d1a803de9c4335": CANONICAL,
    "c42d02b34bb11404af9a15d829fa6d7565caea8b06a70d8860f6e2474ecf277b": "history/dynaforge-cae-0.5.json",  # 0.5 — 핫스팟 소성 기준(11-07)
    "59b4e70b3d308b46574a28dc4b5745a909e4923a5a062fe5ddbdaf17522124fa": "history/dynaforge-cae-0.4.json",  # 0.4 — cae_run.flow_scalars_only
    "72ff9b49edd5a38bc1112268df85de5b61eb36cba09bf3e2bc4c07a08d4c4d64": "history/dynaforge-cae-0.3.json",  # 0.3 — 생산 쪽 첫 배포판
}
LOADED_TYPES = ("cae_campaign", "cae_part", "cae_contact", "cae_load_path", "cae_finding", "cae_hotspot")
SCENARIO_OF = {"sphere": "drop_all_angle", "impact": "impact_all_position", "deep": "single_run"}
REPORT_TYPE = "impact_report"
CAMPAIGN_REPORT = "campaign_report"
WHY_LIMIT = 1000      # 까닭 한 줄의 상한(글자) — 꾸러미가 준 key · 값이 아무리 길어도 응답 · 원장 · 잡 경고가 부풀지 않는다


def _one_line(text: str, limit: int = WHY_LIMIT) -> str:
    """까닭을 찍히는 글자 한 줄 · `limit` 자 안으로 — 찍히지 않는 글자(NUL · 줄바꿈 · 짝 없는 대리 문자)는 `\\x00` 꼴로 풀어 쓰고, 길면
    가운데를 덜어 앞(어느 것)과 뒤(왜)를 남긴다. 까닭은 422 본문 · 번들 `why` · 7-1 원장(JSONB) · 잡 경고에 그대로 실린다 — 날것의 NUL 은
    JSONB 에 못 실려 7-1 원장 쓰기가 깨졌고, 2만 자 key 는 2만 자 까닭이 됐다(검토 3차 11-14 결함 2e · 6b).

    먼저 덜고 푼다 — 전체를 글자마다 풀어 쓴 뒤 줄이면 드는 값이 받은 글자 수를 따른다(천만 자 값 하나의 거절이 수백 MB — 고침 라운드
    검토 11-15 RF-A-2). 풀어 쓴 글자는 줄지 않으니 남길 앞뒤는 받은 글의 앞 · 뒤 `limit` 자 안에서 나오고, 나오는 글은 한 글자도 다르지
    않다."""
    if len(text) > 2 * limit:
        text = text[:limit] + text[-limit:]
    text = "".join(ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii") for ch in text)
    if len(text) <= limit:
        return text
    head = (limit - 3) * 2 // 3
    return text[:head] + " … " + text[len(text) - (limit - 3 - head):]


class OntoPackageError(ValueError):
    """계약에 맞지 않는 꾸러미 — 까닭을 그대로 사람에게 보인다(찍히는 글자 한 줄 · `WHY_LIMIT` 자 안). 아무것도 싣지 않는다."""

    def __init__(self, why: str = ""):
        super().__init__(_one_line(str(why)))


@lru_cache(maxsize=8)
def vocabulary(sha256: str) -> dict:
    """받아들인 판의 어휘. 파일의 바이트 지문이 목록과 다르면 고장이다(정본을 손으로 고치고 목록을 안 고친 것)."""
    name = ACCEPTED.get(sha256)
    if name is None:
        raise OntoPackageError(f"받아들이지 않은 어휘 판입니다(sha256={sha256[:12]}…) — 받아들인 판: "
                               + ", ".join(s[:12] + "…" for s in ACCEPTED))
    raw = (VOCAB_DIR / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise OntoPackageError(f"어휘 파일 {name} 의 지문이 받아들인 판 목록과 다릅니다 — 정본을 고쳤으면 판을 올리고 목록을 고치십시오")
    return json.loads(raw)


def _shape(vocab: dict) -> tuple[dict, dict]:
    types = {t["slug"]: {p["key"]: p for p in t.get("properties") or []} for t in vocab.get("types") or []}
    rels = {r["slug"]: r for r in vocab.get("relation_types") or []}
    return types, rels


def _enum_values(prop: dict) -> set:
    return {o.get("value") if isinstance(o, dict) else o for o in prop.get("enum_options") or []}


def _check_value(where: str, prop: dict, value: Any) -> None:
    kind = prop.get("data_type")
    if kind == "number":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif kind == "bool":
        ok = isinstance(value, bool)
    elif kind == "enum":        # 목록 · 사전은 열거값과 견주기 전에 거른다 — 견주면 TypeError(unhashable)로 깨졌다(검토 3차 11-14 결함 11)
        ok = isinstance(value, (str, int, float, bool)) and value in _enum_values(prop)
    elif kind == "object_ref":
        ok = isinstance(value, str) and bool(value)
    else:
        ok = isinstance(value, str)
    if not ok:
        raise OntoPackageError(f"{where} 값이 어휘의 꼴({kind})과 다릅니다: {value!r}")
    # 모양 규칙(`pattern` — SP 속성 정의의 그 칸) — 글 칸의 길이 · 한 줄을 어휘가 정한다(0.6 소견 failure_mode 부터). 글 전체가 맞아야
    # 한다(`fullmatch` — 끝 줄바꿈 하나도 받지 않는다). 규칙이 없는 칸 · 0.3 ~ 0.5 의 칸은 그대로다
    pattern = prop.get("pattern")
    if pattern and isinstance(value, str) and re.fullmatch(pattern, value) is None:
        raise OntoPackageError(f"{where} 값이 어휘의 모양 규칙({pattern})과 다릅니다({len(value)}자): {value[:80]!r}")
    # ★모양 규칙이 있는 칸은 한 줄이다 — 줄 경계는 `str.splitlines` 의 것 전부(\n · \r 말고도 VT · FF · FS · GS · RS · NEL · U+2028 ·
    #   U+2029). 규칙 글의 `[^\r\n]` 은 \r · \n 만 막아 나머지가 지나갔다(검토 rv_beta2). 규칙 글(어휘 바이트 — 0.6 지문)은 고치지 않고 여기서
    #   막는다 — 규칙 글은 SP 가져오기 · 생산 쪽 검사기가 저마다의 정규식으로 읽는 칸이라 Unicode 줄 경계를 적는 꼴이 엔진마다 다르다.
    #   지금 받아들인 판의 모양 규칙은 모두 한 줄 규칙이다(시험이 본다 — 여러 줄을 허락하는 규칙이 생기면 이 자리를 고친다)
    if pattern and isinstance(value, str) and value.splitlines() != [value]:
        raise OntoPackageError(f"{where} 값이 한 줄이 아닙니다 — 줄을 나누는 글자(VT · FF · NEL · U+2028 · U+2029 같은 것)가 있습니다"
                               f"({len(value)}자): {value[:80]!r}")


def _unstorable(pkg: Any) -> str | None:
    """꾸러미 안에서 Postgres 에 못 싣는 글자(NUL · 짝 없는 대리 문자)가 든 첫 글의 자리와 까닭 — 없으면 None. 칸 이름(dict 의 key)도
    본다. 재귀 대신 쌓기로 돈다(깊은 꾸러미가 파이썬 재귀 한도에 닿지 않게)."""
    stack: list[tuple[str, Any]] = [("", pkg)]
    while stack:
        where, v = stack.pop()
        if isinstance(v, dict):
            stack.extend((f"{where}.{k}" if where else str(k), x) for k, x in reversed(list(v.items())))
            texts = [k for k in v if isinstance(k, str)]
        elif isinstance(v, list):
            stack.extend((f"{where}[{i}]", x) for i, x in reversed(list(enumerate(v))))
            continue
        else:
            texts = [v] if isinstance(v, str) else []
        for s in texts:
            if "\x00" in s:
                return f"{where or '꾸러미'} 에 NUL(\\x00)이 있습니다: {s[:80]!r}"
            try:
                s.encode("utf-8")
            except UnicodeEncodeError:
                return f"{where or '꾸러미'} 에 짝 없는 대리 문자(U+D800 ~ U+DFFF)가 있습니다: {s[:80]!r}"
    return None


def check(pkg: Any, *, report_id: str, report_kind: str, html_sha256: str | None, case_keys: set[str]) -> dict:
    """꾸러미를 검사하고 싣을 행 · 선을 돌려준다. 맞지 않으면 OntoPackageError(아무것도 싣지 않는다).

    → {"vocabulary": {version, sha256}, "rows": [...], "edges": [...], "counts": {...}, "runs": {...}, "warnings": [...]}
    키는 `<report_id>/<꾸러미 키>` 로, 참조 값도 같게 바꾼다. `cae_campaign.report` 는 report_id 로 채운다.
    """
    if not isinstance(pkg, dict) or pkg.get("format") != FORMAT or pkg.get("format_version") != FORMAT_VERSION:
        got = (pkg.get("format"), pkg.get("format_version")) if isinstance(pkg, dict) else type(pkg).__name__
        raise OntoPackageError(f"모르는 꾸러미 꼴입니다({got}) — {FORMAT} v{FORMAT_VERSION} 만 받습니다")
    voc = pkg.get("vocabulary") if isinstance(pkg.get("vocabulary"), dict) else {}
    types, rels = _shape(vocabulary(str(voc.get("sha256") or "")))
    want = SCENARIO_OF.get(report_kind)
    scope = pkg.get("scope") if isinstance(pkg.get("scope"), dict) else {}
    if scope.get("scenario_kind") != want:
        raise OntoPackageError(f"리포트 종류({report_kind})와 꾸러미 범위({scope.get('scenario_kind')!r})가 다릅니다 — {want!r} 여야 합니다")
    warnings: list[str] = []
    src = pkg.get("source") if isinstance(pkg.get("source"), dict) else {}
    html = src.get("html") if isinstance(src.get("html"), dict) else None
    if html and html_sha256 and str(html.get("sha256") or "").lower() != html_sha256.lower():
        raise OntoPackageError(f"이 리포트의 꾸러미가 아닙니다 — 꾸러미가 가리키는 HTML({html.get('file')}) 지문이 리포트 원본과 다릅니다")
    if not html:
        warnings.append("꾸러미에 짝 HTML 지문(source.html)이 없습니다 — 붙인 사람이 고른 리포트를 믿습니다")

    objects = pkg.get("objects") if isinstance(pkg.get("objects"), list) else None
    if not objects:
        raise OntoPackageError("objects 가 비었거나 목록이 아닙니다")
    # 목록 자리에 다른 꼴이 오면 거절한다 — 예전엔 relations 가 사전이면 관계를 조용히 버리고 받아들였고 warnings 가 수면 깨졌다(결함 11)
    for name in ("relations", "warnings"):
        if pkg.get(name) is not None and not isinstance(pkg.get(name), list):
            raise OntoPackageError(f"{name} 가 목록이 아닙니다({type(pkg.get(name)).__name__})")
    relations = pkg.get("relations") or []
    keys: dict[str, set[str]] = {}
    for o in objects:
        t, k = (o.get("type"), o.get("key")) if isinstance(o, dict) else (None, None)
        if not isinstance(t, str) or t not in types or not isinstance(k, str) or not k:
            raise OntoPackageError(f"모르는 타입이거나 key 가 없습니다: {t!r} · {k!r}")
        if k in keys.setdefault(t, set()):
            raise OntoPackageError(f"{t} {k!r} 가 두 번 나옵니다")
        keys[t].add(k)

    rows: list[dict] = []
    for o in objects:
        t, k, props = o["type"], o["key"], o.get("properties") if isinstance(o.get("properties"), dict) else {}
        defs = types[t]
        for name, value in props.items():
            if name not in defs:
                raise OntoPackageError(f"{t} {k!r} 에 어휘에 없는 칸이 있습니다: {name!r}")
            _check_value(f"{t} {k!r} 의 {name}", defs[name], value)
            target = defs[name].get("ref_type_slug")
            if defs[name].get("data_type") == "object_ref" and target != REPORT_TYPE and value not in keys.get(target, ()):
                raise OntoPackageError(f"{t} {k!r} 의 {name} 가 가리키는 {target} {value!r} 가 꾸러미에 없습니다")
        missing = [n for n, d in defs.items() if d.get("required") and n not in props
                   and not (t == "cae_campaign" and n == "report")]           # report 는 받는 쪽이 채운다(계약 §3)
        if missing:
            raise OntoPackageError(f"{t} {k!r} 에 필수 칸이 없습니다: {missing}")
        if t not in LOADED_TYPES:
            continue
        out = {}
        for name, value in props.items():
            d = defs[name]
            out[name] = (f"{report_id}/{value}" if d.get("data_type") == "object_ref" and d.get("ref_type_slug") != REPORT_TYPE
                         else value)
        if t == "cae_campaign":
            out["report"] = report_id
        rows.append({"type_slug": t, "key": f"{report_id}/{k}", "label": str(o.get("label") or k)[:500], "properties": out})

    edges: list[dict] = []
    seen: set[tuple] = set()
    twice: list[str] = []
    for r in relations:
        slug = r.get("relation") if isinstance(r, dict) else None
        src_, dst_ = (r.get("src"), r.get("dst")) if isinstance(r, dict) else (None, None)
        if not isinstance(slug, str) or slug not in rels or not (
                isinstance(src_, list) and isinstance(dst_, list) and len(src_) == len(dst_) == 2
                and all(isinstance(x, str) for x in src_ + dst_)):        # 끝은 [타입, key] 글 둘 — 목록 · 수는 깨지지 않고 거절
            raise OntoPackageError(f"모르는 관계이거나 끝의 꼴이 틀렸습니다: {slug!r}")
        d = rels[slug]
        for (typ, key), allowed in ((src_, d.get("src_type_slugs") or []), (dst_, d.get("dst_type_slugs") or [])):
            if allowed and typ not in allowed:
                raise OntoPackageError(f"관계 {slug} 의 끝 타입 {typ!r} 는 어휘가 허락하지 않습니다({allowed})")
            if key not in keys.get(typ, ()):
                raise OntoPackageError(f"관계 {slug} 의 끝 {typ} {key!r} 가 꾸러미에 없습니다")
        ident = (slug, src_[0], src_[1], dst_[0], dst_[1])        # 만든 쪽의 「같은 관계」 열쇠와 같다(속성은 보지 않는다)
        if ident in seen:
            twice.append(f"{slug} {src_[0]} {src_[1]} → {dst_[0]} {dst_[1]}")
            continue
        seen.add(ident)
        if src_[0] in LOADED_TYPES and dst_[0] in LOADED_TYPES:
            edges.append({"relation": slug, "src_type": src_[0], "src_key": f"{report_id}/{src_[1]}",
                          "dst_type": dst_[0], "dst_key": f"{report_id}/{dst_[1]}",
                          "properties": r.get("properties") if isinstance(r.get("properties"), dict) else None})
    if twice:
        raise OntoPackageError(f"duplicate_relation — 같은 관계가 두 번 이상 나옵니다({len(twice)}곳) — " + " · ".join(twice[:5])
                               + (f" 외 {len(twice) - 5}" if len(twice) > 5 else "")
                               + " — 만든 쪽은 같은 관계(이름 · 양 끝)를 한 번만 싣습니다")
    campaigns = [x for x in rows if x["type_slug"] == "cae_campaign"]
    if len(campaigns) != 1:
        raise OntoPackageError(f"캠페인이 하나여야 합니다(지금 {len(campaigns)})")
    edges.append({"relation": CAMPAIGN_REPORT, "src_type": "cae_campaign", "src_key": campaigns[0]["key"],
                  "dst_type": REPORT_TYPE, "dst_key": report_id, "properties": None})

    run_keys = {str(o["properties"].get("case_key") or "") for o in objects
                if o["type"] == "cae_run" and isinstance(o.get("properties"), dict)}
    matched = sorted(run_keys & case_keys)
    missing_runs = sorted(run_keys - case_keys)
    if run_keys and not matched:
        raise OntoPackageError(f"꾸러미의 런 {len(run_keys)}개가 이 리포트의 각도와 하나도 맞지 않습니다 — 다른 리포트의 꾸러미입니다")
    if missing_runs:
        warnings.append(_one_line(f"꾸러미의 런 {len(missing_runs)}개가 이 리포트에 없습니다(예 {missing_runs[:3]})"))
    # 저장할 수 없는 글자 — 어느 칸이든, 쓰기 앞에서 422 로(예전엔 쓰기에서 깨져 500). 다른 거절(꼴 · 짝 · 겹침 …)이 먼저다 — 그 까닭이 더
    # 구체적이고, 그 까닭에 실린 글자는 한 줄 꼴로 풀려 나간다(`_one_line`)
    bad = _unstorable(pkg)
    if bad:
        raise OntoPackageError(f"저장할 수 없는 글자입니다 — {bad}")
    counts = {"objects": {t: len(v) for t, v in sorted(keys.items())},
              "loaded": {t: sum(1 for x in rows if x["type_slug"] == t) for t in LOADED_TYPES},
              "edges": len(edges)}
    return {"vocabulary": {"version": voc.get("version"), "sha256": voc.get("sha256")}, "rows": rows, "edges": edges,
            "counts": counts, "runs": {"package": len(run_keys), "matched": len(matched),
                                       "missing": [_one_line(k) for k in missing_runs[:20]]},
            # 받아들인 꾸러미의 글도 거절 까닭과 같은 한 줄 다듬기 — 요약 · 7-1 원장 · 잡 경고에 실린다(재검토 11-15 A — 여러 줄 · 수만 자)
            "warnings": warnings + [_one_line(str(w)) for w in pkg.get("warnings") or []]}
