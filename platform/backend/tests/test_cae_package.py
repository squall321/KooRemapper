# 해석 어휘(cae_*) 정본과 꾸러미 검사(app/reports/onto_package.py)를 지키는 시험 — 사용자 결정 10-31 (가) 캠페인 수준만 행으로
"""정본 `platform/core/ontology/dynaforge-cae.json` 은 KooD3plotReader 판 0.3 바이트 그대로여야 한다(배포된 생산 쪽 꾸러미가 그 지문을 싣는다).
꾸러미는 받아들인 판의 어휘로 검사하고, 맞지 않으면 아무것도 싣지 않는다. 픽스처 `fixtures/cae_package_v14_min.json` 은 실물 v14 꾸러미에서
런 둘만 남긴 것이다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.reports import onto_package as op
from app.runner import ontology_def

FIX = Path(__file__).with_name("fixtures") / "cae_package_v14_min.json"
REAL = Path("/home/koopark/claude/KooD3plotReader/KooD3plotReader/.work/ontology")
RID = "01TESTREPORT0000000000000A"
SHA03 = "72ff9b49edd5a38bc1112268df85de5b61eb36cba09bf3e2bc4c07a08d4c4d64"   # 생산 쪽 첫 배포판(0.3)의 어휘 바이트


def _pkg() -> dict:
    return json.loads(FIX.read_text(encoding="utf-8"))


def _cases(pkg: dict) -> set[str]:
    return {o["properties"]["case_key"] for o in pkg["objects"] if o["type"] == "cae_run"}


def _check(pkg: dict, **kw):
    args = {"report_id": RID, "report_kind": "sphere", "html_sha256": pkg["source"]["html"]["sha256"],
            "case_keys": _cases(pkg)}
    args.update(kw)
    return op.check(pkg, **args)


# ── 정본 ────────────────────────────────────────────────────────────────────

def test_the_deployed_producers_bytes_stay_accepted():
    """생산 쪽 배포판은 0.3 바이트를 싣는다 — 정본을 올려도 그 판의 꾸러미가 통해야 한다(history 에 남긴다)."""
    raw = (op.VOCAB_DIR / op.ACCEPTED[SHA03]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SHA03 and json.loads(raw)["_version"] == "0.3"


SHA04 = "59b4e70b3d308b46574a28dc4b5745a909e4923a5a062fe5ddbdaf17522124fa"   # 0.4 — 생산 쪽 eccde7f 배포판


def _vocab(sha: str) -> dict:
    return json.loads((op.VOCAB_DIR / op.ACCEPTED[sha]).read_bytes())


def test_0_4_is_0_3_plus_flow_scalars_only():
    """0.4 = 0.3 에 cae_run.flow_scalars_only(bool) 하나(KooD3plotReader 10-31 정의)."""
    doc, old = _vocab(SHA04), _vocab(SHA03)
    run = next(t for t in doc["types"] if t["slug"] == "cae_run")
    added = run["properties"].pop()
    assert (added["key"], added["data_type"]) == ("flow_scalars_only", "bool")
    doc["_version"] = old["_version"]
    assert doc == old, "0.3 에서 칸 하나 말고 바뀐 것이 있다"


SHA05 = "c42d02b34bb11404af9a15d829fa6d7565caea8b06a70d8860f6e2474ecf277b"   # 0.5 — 생산 쪽 v47(f8f0e22) ~ 배포판


def test_0_5_is_0_4_plus_plastic_hotspot_criteria_in_the_producers_format():
    """0.5 = 0.4 에 핫스팟 소성 기준 둘(plastic_strain · plastic_work)과 기준별 값 칸 넷 — 칸마다 단위가 하나다(사용자 결정 11-07).
    생산 쪽이 바이트 그대로 옮기므로 꼴이 정해져 있다. 0.6 을 올린 뒤에는 history 에 남는다(생산 쪽 배포판이 싣는다)."""
    assert op.ACCEPTED[SHA05] == "history/dynaforge-cae-0.5.json"
    raw = (op.VOCAB_DIR / op.ACCEPTED[SHA05]).read_bytes()
    doc = json.loads(raw)
    assert doc["_version"] == "0.5" and hashlib.sha256(raw).hexdigest() == SHA05
    assert raw == (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode(), "정본 꼴(indent 2 · 한글 그대로 · 끝 줄바꿈)"
    hs = next(t for t in doc["types"] if t["slug"] == "cae_hotspot")
    by = {p["key"]: p for p in hs["properties"]}
    assert by["criterion"]["enum_options"][-2:] == ["plastic_strain", "plastic_work"]
    assert "unit" not in by["plastic_strain_mean"] and "unit" not in by["plastic_strain_max"], "유효소성변형률은 무차원"
    assert by["plastic_work_mean"]["unit"] == by["plastic_work_max"]["unit"] == "mJ/mm³"
    assert by["stress_mean"]["unit"] == by["stress_max"]["unit"] == "MPa"
    # 0.4 로 되돌리면 같아야 한다 — 핫스팟 밖은 바뀐 것이 없다
    old = _vocab(SHA04)
    old_hs = next(t for t in old["types"] if t["slug"] == "cae_hotspot")
    assert [p["key"] for p in hs["properties"] if not p["key"].startswith("plastic_")] == [p["key"] for p in old_hs["properties"]]
    rest = {k: v for k, v in doc.items() if k not in ("_version", "types")}
    assert rest == {k: v for k, v in old.items() if k not in ("_version", "types")}
    assert [t for t in doc["types"] if t["slug"] != "cae_hotspot"] == [t for t in old["types"] if t["slug"] != "cae_hotspot"]


# 0.6 — 셸 · 두꺼운 셸 응력 칸의 뜻(생산 쪽 동의 11-07 · cae-ontology-1031 계획 「다음 어휘 판」). 설명(help)만 바뀐다
SHELL_LAYER = {("cae_part_response", "peak_von_mises"): "최대", ("cae_part_response", "peak_max_principal"): "최대",
               ("cae_part_response", "min_principal"): "최소", ("cae_part_response", "peak_plastic_strain"): "최대",
               ("cae_part", "worst_von_mises"): "최대", ("cae_part", "worst_max_principal"): "최대",
               ("cae_part", "worst_min_principal"): "최소", ("cae_part", "worst_plastic_strain"): "최대"}


FAILURE_MODE = {"key": "failure_mode", "label": "고장 종류", "data_type": "text", "pattern": r"^\S(?:[^\r\n]{0,118}\S)?$"}


def test_the_canonical_is_0_5_with_the_shell_layer_help_and_a_finding_failure_mode():
    """0.6 = 0.5 에서 ① 칸 여덟의 설명 끝에 「셸 · 두꺼운 셸은 적분점 층 극값(σvm · σ1 · εp 층 최대, σ3 층 최소)」 을 더하고 ② 파트 판정
    (cae_part.severity)의 설명을 SP 가져오기 상한(200자) 안으로 줄이고(규칙 그대로 — 사용자 결정 12-03) ③ 소견(cae_finding) 끝에 선택 칸
    `failure_mode`(고장 종류 — 글 · 한 줄 120자 안) 하나를 더한 것뿐이다(사용자 결정 「고장 종류 칸까지 넣어 0.6」 — 설명만 바뀐 판을 따로
    올리지 않고 다음 진짜 판에 묶는다, 생산 쪽 합의 11-07). 그 밖의 칸 이름 · 꼴 · 열거값 · 단위 · 관계는 그대로다. 생산 쪽이 바이트 그대로
    옮기므로 꼴(indent 2 · 한글 그대로 · 끝 줄바꿈)도 본다."""
    raw = (op.VOCAB_DIR / op.CANONICAL).read_bytes()
    doc = json.loads(raw)
    assert doc["_version"] == "0.6" and op.ACCEPTED.get(hashlib.sha256(raw).hexdigest()) == op.CANONICAL
    assert raw == (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode(), "정본 꼴(indent 2 · 한글 그대로 · 끝 줄바꿈)"
    old = _vocab(SHA05)
    finding = next(t for t in doc["types"] if t["slug"] == "cae_finding")
    added = finding["properties"][-1]
    assert {k: v for k, v in added.items() if k != "help"} == FAILURE_MODE, added
    assert not added.get("required"), "선택 칸이다 — 0.3 ~ 0.5 꾸러미 · 고장 종류를 모르는 소견은 싣지 않는다"
    assert "닫힌 목록이 아니다" in added["help"] and "코어 다리(indicates)" in added["help"] and len(added["help"]) <= 200, added
    doc = {**doc, "types": [{**t, "properties": t["properties"][:-1]} if t["slug"] == "cae_finding" else t for t in doc["types"]]}
    changed = {}
    for t, ot in zip(doc["types"], old["types"], strict=True):
        assert t["slug"] == ot["slug"]
        for p, op_ in zip(t.get("properties") or [], ot.get("properties") or [], strict=True):
            if p != op_:
                assert {k for k in set(p) | set(op_) if p.get(k) != op_.get(k)} == {"help"}, (t["slug"], p["key"])
                if (t["slug"], p["key"]) == ("cae_part", "severity"):
                    # SP 가져오기 상한(도움말 200자)에 맞춰 줄였다 — 규칙(안전율 · 가속도 문턱 · UNKNOWN)은 그대로(사용자 결정 12-03)
                    assert len(p["help"]) <= 200 < len(op_["help"]), p["help"]
                    for word in ("< 1 CRITICAL", "< 1.5 WARNING", "> 200,000 G CRITICAL", "> 50,000 G WARNING", "UNKNOWN"):
                        assert word in p["help"], word
                    continue
                assert p["help"].startswith(op_["help"] + " "), "옛 설명을 지우지 않고 뒤에 더한다"
                changed[(t["slug"], p["key"])] = p["help"][len(op_["help"]):]
    assert set(changed) == set(SHELL_LAYER), set(changed) ^ set(SHELL_LAYER)
    for k, extreme in SHELL_LAYER.items():
        assert "셸 · 두꺼운 셸" in changed[k] and f"적분점 층 가운데 {extreme}" in changed[k], (k, changed[k])
    strip = lambda d: {**d, "_version": None, "types": [{**t, "properties": [{k: v for k, v in p.items() if k != "help"}
                                                                            for p in t.get("properties") or []]}
                                                        for t in d["types"]]}
    assert strip(doc) == strip(old), "설명 · 고장 종류 칸 말고 바뀐 것이 있다"


def test_every_help_in_the_canonical_fits_the_sp_importer():
    """SP 가져오기는 도움말이 200자를 넘으면 파일째 거절한다 — 정본(그리고 가져오기 사본)의 모든 도움말이 그 안이어야 한다."""
    doc = json.loads((op.VOCAB_DIR / op.CANONICAL).read_bytes())
    long_ = [(t["slug"], p["key"], len(p.get("help", ""))) for t in doc["types"] for p in t.get("properties") or []
             if len(p.get("help", "")) > 200]
    long_ += [(r["slug"], p["key"], len(p.get("help", ""))) for r in doc.get("relation_types") or []
              for p in r.get("properties") or [] if len(p.get("help", "")) > 200]
    assert not long_, long_


def test_every_accepted_version_is_on_disk_with_its_fingerprint():
    """받아들인 판 목록과 파일이 어긋나면 그 판의 꾸러미를 검사할 수 없다 — 정본을 올리며 옛 바이트를 안 옮긴 것이다."""
    assert op.CANONICAL in op.ACCEPTED.values()
    for sha, name in op.ACCEPTED.items():
        assert hashlib.sha256((op.VOCAB_DIR / name).read_bytes()).hexdigest() == sha, name


def test_the_canonical_vocabulary_passes_our_validator_alone_and_with_core():
    doc, rep = ontology_def.load(op.VOCAB_DIR / op.CANONICAL)
    assert rep.ok and not rep.notes, (rep.faults, rep.notes)
    core = json.loads((op.VOCAB_DIR / "dynaforge-core.json").read_text(encoding="utf-8"))
    both = {"groups": (core.get("groups") or []) + (doc.get("groups") or []), "types": core["types"] + doc["types"],
            "relation_types": (core.get("relation_types") or []) + (doc.get("relation_types") or [])}
    merged = ontology_def.validate(both)
    assert merged.ok and not merged.notes, merged.faults


# ── 받아들임 ────────────────────────────────────────────────────────────────

def test_a_matching_package_becomes_campaign_level_rows_and_edges():
    got = _check(_pkg())
    by = {}
    for r in got["rows"]:
        by.setdefault(r["type_slug"], []).append(r)
    assert {t: len(v) for t, v in by.items()} == {"cae_campaign": 1, "cae_part": 23, "cae_contact": 27,
                                                  "cae_load_path": 21, "cae_finding": 22}
    assert not {"cae_run", "cae_part_response", "cae_load_transfer"} & set(by), "런 단위는 행으로 싣지 않는다(결정 (가))"
    assert all(r["key"].startswith(f"{RID}/") for r in got["rows"])
    camp = by["cae_campaign"][0]
    assert camp["properties"]["report"] == RID and camp["key"] == f"{RID}/campaign"
    part = next(p for p in by["cae_part"] if p["properties"].get("worst_von_mises_run"))
    assert part["properties"]["campaign"] == f"{RID}/campaign"
    assert part["properties"]["worst_von_mises_run"].startswith(f"{RID}/run/Run_")
    rel = {}
    for e in got["edges"]:
        rel[e["relation"]] = rel.get(e["relation"], 0) + 1
    assert rel == {"contact_side": 51, "path_between": 42, "finding_about": 21, "campaign_report": 1}
    assert next(e for e in got["edges"] if e["relation"] == "campaign_report")["dst_key"] == RID
    assert any((e["properties"] or {}).get("role") for e in got["edges"] if e["relation"] == "contact_side")
    assert got["vocabulary"] == {"version": "0.3", "sha256": SHA03}
    assert got["runs"] == {"package": 2, "matched": 2, "missing": []}


def test_some_runs_missing_from_the_report_is_a_warning_not_a_refusal():
    pkg = _pkg()
    one = sorted(_cases(pkg))[:1]
    got = _check(pkg, case_keys=set(one))
    assert got["runs"]["matched"] == 1 and any("이 리포트에 없습니다" in w for w in got["warnings"])


def test_each_package_is_checked_with_its_own_version():
    """0.4 꾸러미는 flow_scalars_only 를 실을 수 있고, 0.3 꾸러미가 그 칸을 실으면 거절한다 — 판마다 그 판의 어휘로."""
    pkg = _pkg()
    pkg["vocabulary"].update(version="0.4", sha256=SHA04)
    _obj(pkg, "cae_run")["properties"]["flow_scalars_only"] = True
    got = _check(pkg)
    assert got["vocabulary"] == {"version": "0.4", "sha256": SHA04} and got["rows"]
    _bad(lambda p: _obj(p, "cae_run")["properties"].update(flow_scalars_only=True), word="어휘에 없는 칸")


def test_a_plastic_hotspot_is_taken_from_0_5_and_refused_by_0_4():
    """핫스팟 소성 기준은 0.5 꾸러미만 실을 수 있다 — 0.4 꾸러미가 실으면 열거값 밖으로 거절한다(판마다 그 판의 어휘)."""
    sha05 = SHA05
    response = _obj(_pkg(), "cae_part_response")["key"]
    hotspot = {"type": "cae_hotspot", "key": "hs/plastic/1", "label": "소성 1",
               "properties": {"response": response, "criterion": "plastic_strain", "element_type": "solid", "rank": 1,
                              "element_count": 3, "plastic_strain_mean": 0.012, "plastic_strain_max": 0.03}}
    pkg = _pkg()
    pkg["vocabulary"].update(version="0.5", sha256=sha05)
    pkg["objects"].append(hotspot)
    got = _check(pkg)
    hs = [r for r in got["rows"] if r["type_slug"] == "cae_hotspot"]
    assert hs and hs[0]["properties"]["plastic_strain_max"] == 0.03
    pkg4 = _pkg()
    pkg4["vocabulary"].update(version="0.4", sha256=SHA04)
    pkg4["objects"].append(dict(hotspot, properties={**hotspot["properties"]}))
    with pytest.raises(op.OntoPackageError) as exc:
        _check(pkg4)
    assert "어휘" in str(exc.value), str(exc.value)


def test_a_0_6_package_loads_like_the_same_0_5_package():
    """0.6 은 설명만 바뀐 판이다 — 같은 객체를 0.6 지문으로 실은 꾸러미가 0.5 와 같은 행 · 선으로 들어온다(소성 핫스팟 포함)."""
    sha06 = next(s for s, n in op.ACCEPTED.items() if n == op.CANONICAL)
    response = _obj(_pkg(), "cae_part_response")["key"]
    hotspot = {"type": "cae_hotspot", "key": "hs/plastic/1", "label": "소성 1",
               "properties": {"response": response, "criterion": "plastic_strain", "element_type": "shell", "rank": 1,
                              "element_count": 3, "plastic_strain_mean": 0.012, "plastic_strain_max": 0.03}}
    got = {}
    for ver, sha in (("0.5", SHA05), ("0.6", sha06)):
        pkg = _pkg()
        pkg["vocabulary"].update(version=ver, sha256=sha)
        pkg["objects"].append(copy.deepcopy(hotspot))
        got[ver] = _check(pkg)
    assert got["0.6"]["vocabulary"] == {"version": "0.6", "sha256": sha06}
    assert got["0.6"]["rows"] == got["0.5"]["rows"] and got["0.6"]["edges"] == got["0.5"]["edges"]


def _sha06() -> str:
    return next(s for s, n in op.ACCEPTED.items() if n == op.CANONICAL)


def _finding_pkg(ver: str, sha: str, value) -> dict:
    pkg = _pkg()
    pkg["vocabulary"].update(version=ver, sha256=sha)
    _obj(pkg, "cae_finding")["properties"]["failure_mode"] = value
    return pkg


def test_a_0_6_finding_carries_its_failure_mode_and_older_versions_refuse_it():
    """0.6 소견은 고장 종류(`failure_mode`)를 실을 수 있고 그 값이 행에 그대로 간다 — 0.5 꾸러미가 그 칸을 실으면 어휘에 없는 칸으로
    거절한다(판마다 그 판의 어휘). 칸이 없는 0.6 소견도 그대로다(선택 칸)."""
    got = _check(_finding_pkg("0.6", _sha06(), "crack"))
    rows = [r for r in got["rows"] if r["type_slug"] == "cae_finding"]
    assert [r["properties"].get("failure_mode") for r in rows].count("crack") == 1, rows
    plain = _pkg()
    plain["vocabulary"].update(version="0.6", sha256=_sha06())
    assert all("failure_mode" not in r["properties"] for r in _check(plain)["rows"] if r["type_slug"] == "cae_finding")
    with pytest.raises(op.OntoPackageError) as exc:
        _check(_finding_pkg("0.5", SHA05, "crack"))
    assert "어휘에 없는 칸" in str(exc.value) and "failure_mode" in str(exc.value), str(exc.value)


@pytest.mark.parametrize("value, word", [
    (3, "꼴(text)"), (None, "꼴(text)"), ("x" * 121, "모양 규칙"), ("", "모양 규칙"), (" crack", "모양 규칙"),
    ("crack ", "모양 규칙"), ("crack\n", "모양 규칙"), ("solder\njoint", "모양 규칙")])
def test_a_failure_mode_that_is_not_one_short_line_is_refused(value, word):
    """고장 종류는 글 한 줄 · 앞뒤 공백 없이 120자 안이다(어휘의 모양 규칙 — 받는 쪽은 그 글을 코어 다리의 부르는 글로 쓴다). 어긋나면
    통째로 거절한다 — 끝 줄바꿈 하나도(`fullmatch`)."""
    with pytest.raises(op.OntoPackageError) as exc:
        _check(_finding_pkg("0.6", _sha06(), value))
    assert word in str(exc.value) and "failure_mode" in str(exc.value), str(exc.value)


def test_a_failure_mode_of_exactly_120_characters_is_taken():
    got = _check(_finding_pkg("0.6", _sha06(), "균" * 120))
    assert any(r["properties"].get("failure_mode") == "균" * 120 for r in got["rows"])


# `str.splitlines` 가 줄을 나누는 글자 가운데 \r · \n 이 아닌 것 — 어휘 규칙 글의 `[^\r\n]` 이 지나보내던 것
LINE_BREAKS = ["\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", " ", " "]


@pytest.mark.parametrize("sep", LINE_BREAKS, ids=lambda s: f"U+{ord(s):04X}")
def test_a_failure_mode_split_by_any_unicode_line_boundary_is_refused(sep):
    """「한 줄」 은 `str.splitlines` 의 줄 경계 전부다 — 어휘의 규칙 글 `[^\\r\\n]` 은 \\r · \\n 만 막아 VT · FF · FS · GS · RS · NEL ·
    U+2028 · U+2029 가 가운데에서 지나갔다(검토 rv_beta2). 규칙 글(0.6 지문)은 그대로 두고 검사가 막는다(`_check_value`)."""
    assert len(f"a{sep}b".splitlines()) == 2, "시험의 전제 — 이 글자는 줄을 나눈다"
    with pytest.raises(op.OntoPackageError) as exc:
        _check(_finding_pkg("0.6", _sha06(), f"solder{sep}joint"))
    assert "한 줄이 아닙니다" in str(exc.value) and "failure_mode" in str(exc.value), str(exc.value)


def test_every_shape_rule_we_accept_is_a_one_line_rule():
    """검사는 모양 규칙(`pattern`)이 있는 칸을 한 줄로 본다(`_check_value` — str.splitlines) — 받아들인 판의 규칙이 모두 줄바꿈을 막는
    규칙이라 그렇다. 여러 줄을 허락하는 규칙이 생기면 이 시험이 먼저 알린다(그때 검사를 고친다)."""
    seen = []
    for sha in op.ACCEPTED:
        for t in _vocab(sha)["types"]:
            for p in t.get("properties") or []:
                if p.get("pattern"):
                    seen.append((t["slug"], p["key"]))
                    assert re.fullmatch(p["pattern"], "a\nb") is None, (t["slug"], p["key"], p["pattern"])
    assert ("cae_finding", "failure_mode") in seen, seen


def _put(pkg: dict, where: str, bad: str) -> str:
    """꾸러미의 한 자리(`where`)에 그 글자를 넣고 까닭이 댈 자리 조각을 돌려준다."""
    f, i = _obj(pkg, "cae_finding"), pkg["objects"].index(_obj(pkg, "cae_finding"))
    if where == "failure_mode":
        f["properties"]["failure_mode"] = f"cr{bad}ack"
        return f"objects[{i}].properties.failure_mode 에"
    if where == "title":
        f["properties"]["title"] += bad
        return f"objects[{i}].properties.title 에"
    if where == "label":
        f["label"] += bad
        return f"objects[{i}].label 에"
    if where == "detail":
        f["properties"]["detail"] = bad + f["properties"]["detail"]
        return f"objects[{i}].properties.detail 에"
    if where == "relation_property":
        pkg["relations"][0]["properties"]["role"] += bad
        return "relations[0].properties.role 에"
    if where == "producer":
        pkg["producer"]["version"] = f"v{bad}"
        return "producer.version 에"
    if where == "html_file":
        pkg["source"]["html"]["file"] = f"report{bad}.html"
        return "source.html.file 에"
    if where == "field_name":
        pkg["units"] = {**(pkg.get("units") or {}), f"x{bad}": "y"}
        return "units 에"
    assert where == "warning", where
    pkg["warnings"] = ["멀쩡한 경고", f"경고{bad}"]
    return "warnings[1] 에"


@pytest.mark.parametrize("bad", ["\x00", "\ud800", "\udcff"], ids=["NUL", "lone_high_surrogate", "lone_low_surrogate"])
@pytest.mark.parametrize("where", ["failure_mode", "title", "label", "detail", "relation_property", "producer", "html_file",
                                   "field_name", "warning"])
def test_a_character_postgres_cannot_store_is_refused_wherever_it_sits(where, bad):
    """NUL · 짝 없는 대리 문자는 Postgres 에 못 실린다 — 예전엔 검사를 지나 쓰기에서 깨져 500(22P05 · 22P02)이었다(검토 rv_beta2 — 0.6
    고장 종류의 모양 규칙도 그 글자를 지나보냈다). 칸마다가 아니라 꾸러미 통째로 본다 — 저장하는 글(행의 칸 · 이름 · key, 선의 속성, 요약의
    만든 쪽 · 짝 HTML · 단위 · 경고)이 다 거기 있다. 까닭은 자리를 대고 그 글자를 찍히는 꼴로 푼다. 고장 종류가 없는 소견 · 0.3 꾸러미도
    같다(판과 상관없다)."""
    pkg = _finding_pkg("0.6", _sha06(), "crack")
    at = _put(pkg, where, bad)
    with pytest.raises(op.OntoPackageError) as exc:
        _check(pkg)
    msg = str(exc.value)
    assert msg.startswith("저장할 수 없는 글자입니다 — ") and at in msg, msg
    assert msg.isprintable() and bad.encode("unicode_escape").decode("ascii") in msg, msg
    if where != "failure_mode":
        old = _pkg()                    # 0.3 꾸러미(고장 종류 칸이 없는 판)도 같은 자리에서 거절한다
        _put(old, where, bad)
        with pytest.raises(op.OntoPackageError) as exc03:
            _check(old)
        assert str(exc03.value).startswith("저장할 수 없는 글자입니다"), str(exc03.value)


def test_a_storable_odd_character_still_passes():
    """막는 것은 Postgres 가 못 싣는 글자(NUL · 짝 없는 대리 문자)와 고장 종류의 줄 경계뿐이다 — 찍히지 않는 다른 글자(폭 없는 빈칸 ·
    제어 문자 · 짝 맞는 대리 문자로 쓰는 이모지)는 예전처럼 싣는다."""
    pkg = _finding_pkg("0.6", _sha06(), "​crack")
    f = _obj(pkg, "cae_finding")
    f["properties"]["title"] += "\x01\x7f🔥"
    f["label"] += " "
    rows = [r for r in _check(pkg)["rows"] if r["key"].endswith("/" + f["key"])]
    assert rows[0]["properties"]["failure_mode"] == "​crack" and rows[0]["properties"]["title"].endswith("\x01\x7f🔥"), rows


# ── 거절 — 아무것도 싣지 않는다 ─────────────────────────────────────────────

def _bad(mutate, *, kw=None, word=""):
    pkg = copy.deepcopy(_pkg())
    mutate(pkg)
    with pytest.raises(op.OntoPackageError) as exc:
        _check(pkg, **(kw or {}))
    assert word in str(exc.value), str(exc.value)


def _obj(pkg, typ):
    return next(o for o in pkg["objects"] if o["type"] == typ)


def test_refusals():
    _bad(lambda p: p.update(format="other"), word="모르는 꾸러미 꼴")
    _bad(lambda p: p["vocabulary"].update(sha256="0" * 64), word="받아들이지 않은 어휘 판")
    _bad(lambda p: None, kw={"report_kind": "impact"}, word="범위")
    _bad(lambda p: None, kw={"html_sha256": "f" * 64}, word="이 리포트의 꾸러미가 아닙니다")
    _bad(lambda p: None, kw={"case_keys": {"Run_other"}}, word="하나도 맞지 않습니다")
    _bad(lambda p: _obj(p, "cae_part")["properties"].update(made_up=1), word="어휘에 없는 칸")
    _bad(lambda p: _obj(p, "cae_part")["properties"].update(severity="BAD"), word="어휘의 꼴(enum)")
    _bad(lambda p: _obj(p, "cae_part")["properties"].update(campaign="nope"), word="꾸러미에 없습니다")
    _bad(lambda p: _obj(p, "cae_part")["properties"].pop("part_id"), word="필수 칸")
    _bad(lambda p: p["relations"][0].update(relation="made_up"), word="모르는 관계")
    _bad(lambda p: p["relations"][0].update(dst=["cae_part", "part/999999"]), word="꾸러미에 없습니다")
    _bad(lambda p: p["objects"].append(copy.deepcopy(_obj(p, "cae_part"))), word="두 번")
    _bad(lambda p: p["relations"].append(copy.deepcopy(p["relations"][0])), word="duplicate_relation")


def _shape_spots(pkg) -> list[tuple]:
    """꾸러미의 자리마다 하나씩(목록의 번호는 무늬로 접어 같은 무늬의 첫 자리만) — 값을 다른 꼴로 바꿔 볼 자리."""
    out, seen = [], set()

    def walk(v, path):
        pattern = tuple("*" if isinstance(x, int) else x for x in path)
        if path and pattern not in seen:
            seen.add(pattern)
            out.append(path)
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, path + (k,))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, path + (i,))
    walk(pkg, ())
    return out


def test_a_value_of_the_wrong_shape_anywhere_is_refused_not_crashed():
    """글이 올 자리에 목록 · 사전 · 수가 오거나(칸 값 · 관계 끝 · 관계 이름 · 객체 type) `relations` · `warnings` 가 목록이 아니면 검사가
    TypeError 로 깨져 REST 는 일반 500, 번들은 「꾸러미만 다시 붙여라」 를 내고 그 길도 늘 500 이었다(검토 3차 11-14 결함 11). 이제 어느
    자리든 다른 꼴의 값은 거절(OntoPackageError → 422)이거나 받아들여진다 — 다른 예외로 깨지지 않는다. 목록이 아닌 `relations`(예전엔
    조용히 관계를 버리고 받아들였다) · `warnings` 는 거절이다."""
    base = _pkg()
    args = {"report_id": RID, "report_kind": "sphere", "html_sha256": base["source"]["html"]["sha256"], "case_keys": _cases(base)}
    crashed = []
    for path in _shape_spots(base):
        for odd in (["x"], {"x": 1}, 5, None, True):
            pkg = copy.deepcopy(base) if path[0] in ("objects", "relations") else dict(base)
            node = pkg
            for k in path[:-1]:
                node[k] = copy.deepcopy(node[k]) if node is pkg else node[k]
                node = node[k]
            node[path[-1]] = odd
            try:
                op.check(pkg, **args)
            except op.OntoPackageError:
                pass
            except Exception as exc:  # noqa: BLE001 — 깨진 자리를 모아 한 번에 보인다
                crashed.append(f"{'.'.join(map(str, path))} = {odd!r}: {type(exc).__name__}: {exc}")
    assert not crashed, f"{len(crashed)}곳에서 깨졌다 — " + " | ".join(crashed[:8])
    for name, odd in (("relations", {}), ("relations", "x"), ("warnings", 5), ("warnings", {"a": 1}), ("warnings", "글")):
        pkg = copy.deepcopy(base)
        pkg[name] = odd
        with pytest.raises(op.OntoPackageError) as exc:
            op.check(pkg, **args)
        assert name in str(exc.value), str(exc.value)


def test_text_from_an_accepted_package_is_one_bounded_printable_line():
    """받아들인 꾸러미의 글(꾸러미 경고 · 리포트에 없는 런 키와 그 경고)도 거절 까닭과 같은 한 줄 다듬기(`_one_line`)를 거친다 —
    요약 · 7-1 원장 · 잡 경고에 그대로 실려 여러 줄 · 수만 자 글이 들어갔다(재검토 11-15 A 의 관찰 — main 에도 있던 것)."""
    pkg = copy.deepcopy(_pkg())
    pkg["warnings"] = ["첫 줄\n둘째 줄\x0b셋째", "가" * 30000, 7]
    keys = _cases(pkg)
    run = next(o for o in pkg["objects"] if o["type"] == "cae_run")
    run["properties"]["case_key"] = "없는 런\n" + "x" * 5000
    got = _check(pkg, case_keys=keys)
    texts = got["warnings"] + got["runs"]["missing"]
    assert len(got["warnings"]) == 4 and got["runs"]["missing"], got["warnings"]
    for t in texts:
        assert t.isprintable() and len(t) <= op.WHY_LIMIT, (len(t), t[:120])
    assert got["warnings"][1] == "첫 줄\\n둘째 줄\\x0b셋째" and got["warnings"][3] == "7", got["warnings"]


def test_a_relation_listed_twice_is_refused_by_name():
    """같은 관계(이름 · 양 끝)가 두 번이면 검사가 거절하고 어느 선인지 말한다 — 속성만 달라도 같은 관계다(선의 유일 제약 · 만든 쪽
    package.relate 의 열쇠와 같다). 예전에는 검사를 지나 본 쓰기가 유일 제약에서 깨졌다(결정 11-12)."""
    pkg = copy.deepcopy(_pkg())
    one, two = copy.deepcopy(pkg["relations"][0]), copy.deepcopy(pkg["relations"][1])
    one["properties"] = {"role": "다른 속성"}
    pkg["relations"] += [one, two, copy.deepcopy(two)]
    with pytest.raises(op.OntoPackageError) as exc:
        _check(pkg)
    msg = str(exc.value)
    name = lambda r: f"{r['relation']} {r['src'][0]} {r['src'][1]} → {r['dst'][0]} {r['dst'][1]}"   # noqa: E731
    assert msg.startswith("duplicate_relation") and "(3곳)" in msg, msg
    assert name(one) in msg and name(two) in msg, msg


def test_a_relation_with_an_unloaded_end_listed_twice_is_refused_too():
    """끝이 행으로 실리지 않는 타입(런 · 파트 응답 · 하중 전달)인 관계도 두 번이면 거절한다 — 그런 관계는 선으로 싣지 않지만 겹침은 꾸러미의
    모든 관계에서 본다(만든 쪽 열쇠는 타입을 가리지 않는다). 픽스처의 관계는 모두 실리는 타입 사이라(contact_side · path_between ·
    finding_about) 이 갈래는 따로 잰다(검토 3차 11-14 — 겹침 검사를 실리는 타입 사이로 좁혀도 시험이 모두 초록이었다)."""
    for slug, src, dst in (("run_of", "cae_run", "cae_campaign"), ("response_in", "cae_part_response", "cae_run"),
                           ("response_of", "cae_part_response", "cae_part"), ("transfer_via", "cae_load_transfer", "cae_contact")):
        assert not {src, dst} <= set(op.LOADED_TYPES), f"{slug} — 한 끝은 행으로 실리지 않는 타입이어야 이 갈래를 잰다"
        pkg = copy.deepcopy(_pkg())
        one = {"relation": slug, "src": [src, _obj(pkg, src)["key"]], "dst": [dst, _obj(pkg, dst)["key"]]}
        pkg["relations"] += [one, copy.deepcopy(one)]
        with pytest.raises(op.OntoPackageError) as exc:
            _check(pkg)
        msg = str(exc.value)
        assert msg.startswith("duplicate_relation") and "(1곳)" in msg, msg
        assert f"{slug} {src} {one['src'][1]} → {dst} {one['dst'][1]}" in msg, msg


def _refusal(mutate, **kw) -> str:
    pkg = copy.deepcopy(_pkg())
    mutate(pkg)
    with pytest.raises(op.OntoPackageError) as exc:
        _check(pkg, **kw)
    return str(exc.value)


def _same_relation_twice(pkg, key):
    """`key` 를 가진 파트를 하나 더 두고, 그 파트를 가리키는 같은 관계를 두 번 싣는다."""
    side = next(r for r in pkg["relations"] if r["relation"] == "contact_side")
    pkg["objects"].append({**copy.deepcopy(_obj(pkg, "cae_part")), "key": key})
    pkg["relations"] += [{**copy.deepcopy(side), "dst": ["cae_part", key]} for _ in range(2)]


def _same_object_twice(pkg, key):
    big = {**copy.deepcopy(_obj(pkg, "cae_part")), "key": key}
    pkg["objects"] += [big, copy.deepcopy(big)]


def test_a_refusal_is_one_bounded_printable_line():
    """까닭 문장은 꾸러미가 준 key · 값이 어떻든 찍히는 글자 한 줄 · 상한 안이다 — 그대로 422 본문 · 번들 `why` · 7-1 원장(JSONB) · 잡 경고에
    실린다. 겹친 관계의 까닭은 key 를 날것으로 실어 NUL · 줄바꿈이 그대로 나갔고(7-1 원장 쓰기가 그 글자에 깨졌다), 2만 자 key 는 어느
    거절에서나 2만 자 까닭이 됐다(검토 3차 11-14 결함 2e · 6b). 길면 가운데를 덜어 앞(어느 것)과 뒤(왜)를 남긴다."""
    odd = _refusal(lambda p: _same_relation_twice(p, "part/\x00a\nb\udcff"))
    assert odd.startswith("duplicate_relation") and odd.isprintable(), repr(odd)
    assert "part/\\x00a\\nb\\udcff" in odd, odd          # 무슨 글자였는지는 풀어 쓴 꼴로 남는다
    long = _refusal(lambda p: _same_relation_twice(p, "part/" + "k" * 20000))
    assert len(long) <= op.WHY_LIMIT and long.startswith("duplicate_relation") and long.endswith("한 번만 싣습니다"), long[:300]
    older = _refusal(lambda p: _same_object_twice(p, "part/" + "k" * 20000))
    assert len(older) <= op.WHY_LIMIT and older.startswith("cae_part 'part/kkk") and older.endswith("가 두 번 나옵니다"), older[:300]
    name = _refusal(lambda p: p["source"]["html"].update(file="a\x00b\n.html"), html_sha256="f" * 64)
    assert name.isprintable() and "이 리포트의 꾸러미가 아닙니다" in name, repr(name)


def test_an_ordinary_refusal_reads_as_before():
    """상한 안의 까닭은 한 글자도 바뀌지 않는다 — 실물 꾸러미의 key(가장 긴 것 35자)로 겹친 관계 일곱 곳을 말하는 문장이 그대로다."""
    pkg = copy.deepcopy(_pkg())
    pkg["relations"] += [copy.deepcopy(r) for r in pkg["relations"][:7]]
    with pytest.raises(op.OntoPackageError) as exc:
        _check(pkg)
    msg = str(exc.value)
    shown = " · ".join(f"{r['relation']} {r['src'][0]} {r['src'][1]} → {r['dst'][0]} {r['dst'][1]}" for r in pkg["relations"][:5])
    assert msg == ("duplicate_relation — 같은 관계가 두 번 이상 나옵니다(7곳) — " + shown
                   + " 외 2 — 만든 쪽은 같은 관계(이름 · 양 끝)를 한 번만 싣습니다"), msg


def _escape_then_cut(text: str, limit: int = op.WHY_LIMIT) -> str:
    """견줄 기준 — 전체를 풀어 쓴 뒤 줄인다(`c4a04f5` 가 처음 낸 꼴)."""
    text = "".join(ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii") for ch in text)
    if len(text) <= limit:
        return text
    head = (limit - 3) * 2 // 3
    return text[:head] + " … " + text[len(text) - (limit - 3 - head):]


def test_a_huge_refusal_costs_what_it_keeps_not_what_it_was_given():
    """까닭을 한 줄로 만드는 값은 남기는 글자 수에 달렸지 받은 글자 수에 달리지 않는다 — 전체를 글자마다 풀어 쓴 뒤 줄이면 값 하나가
    천만 자인 꾸러미의 거절 한 번이 수백 MB 를 쓴다(고침 라운드 검토 11-15 RF-A-2 — 19 KB 올리기 하나가 API 에서 780 MB). 먼저 덜고
    풀어도 나오는 글은 한 글자도 다르지 않다 — 풀어 쓴 글자는 줄지 않으니 남길 앞뒤는 받은 글의 앞뒤 `limit` 자 안에서 나온다."""
    import tracemalloc
    # 되풀이 없는 찍히는 글 — 남는 앞 664 자 · 뒤 333 자가 받은 글의 꼭 그만큼에서 나온다(덜 남기는 고침은 여기서 갈린다)
    plain = "".join(f"{i:x}." for i in range(3000))
    for n in (0, 1, 664, 665, 998, 1000, 1001, 1999, 2000, 2001, 2003, 5000, len(plain)):
        text = plain[:n]
        assert op._one_line(text) == _escape_then_cut(text), n
        for at in (0, 332, 333, 334, 663, 664, 665, 999, 1000, 1001):      # 덜어 내는 자리 둘레에 못 찍는 글자를 둔다(앞 · 뒤에서 세어)
            for ch in ("\x00", "\n", "\udcff"):
                for seen in (text[:at] + ch + text[at:], text[:max(n - at, 0)] + ch + text[max(n - at, 0):]):
                    assert op._one_line(seen) == _escape_then_cut(seen), (n, at, ch)
    dense = "".join("\x00\n\udcff\u2028\x7f"[i % 5] + plain[i] for i in range(5000))       # 못 찍는 글자가 절반인 글
    assert op._one_line(dense) == _escape_then_cut(dense)
    # 풀어 쓰면 다섯 글자(`\x00가`)가 되풀이된다 — 남는 앞 664 자 · 뒤 333 자는 그 무늬의 앞뒤다
    big, unit = "\x00가" * 1_000_000, "\\x00가" * 200
    tracemalloc.start()
    try:
        got = op._one_line(big)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert got == unit[:664] + " … " + unit[-333:], got[:80]
    assert peak < 1_000_000, f"이백만 자 까닭을 한 줄로 만드는 데 {peak:,} 바이트를 썼다"


# ── 실물(다른 리포의 표본이 있을 때) ─────────────────────────────────────────

@pytest.mark.skipif(not REAL.exists(), reason="KooD3plotReader 표본 없음")
@pytest.mark.parametrize("rel,kind", [("v14/report.ontology.json", "sphere"),
                                      ("impA/impact_report.ontology.json", "impact"),
                                      ("deep/report.ontology.json", "deep")])
def test_the_producers_real_samples_pass(rel, kind):
    p = REAL / rel
    if not p.exists():
        pytest.skip(f"{rel} 없음")
    pkg = json.loads(p.read_text(encoding="utf-8"))
    html = (pkg.get("source") or {}).get("html") or {}
    got = op.check(pkg, report_id=RID, report_kind=kind, html_sha256=html.get("sha256"), case_keys=_cases(pkg))
    assert got["rows"] and got["runs"]["matched"] == got["runs"]["package"]
