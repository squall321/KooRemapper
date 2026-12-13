# 해석 객체 → 코어 다리(core-link SRC-08) 시험 — 정확 일치만 규칙 선 · 후보 · 사람 선 보존 · 끊긴 사람 선 · 타입 검사 · 가시성
"""실제 dev DB 에 사용자 · 세션 · 리포트(각도 둘)를 만들고 실물 v14 꾸러미 픽스처(`fixtures/cae_package_v14_min.json` — 파트 23 · 소견 22 ·
캠페인 1)를 싣는다. 코어 거울은 이 시험이 잠깐 넣는 허브 행(part · failure_mode · analysis_method)과 우리 별칭 · 옛 key 다 — 정해진
key 로 넣고 앞뒤에 지운다(dev 거울에는 이 세 타입이 없다 — 받을 타입 기본값 밖).

거울 픽스처가 v14 에 낳는 것(손으로 셈 — 아래 EXPECT).
  파트  규칙 6 — part/2(옛 key) · part/3(이름) · part/18(허브 별칭) · part/20(우리 별칭) · part/21(key) · part/23(살아 있는 것이 하나도
        안 맞아 그만 쓴 객체로 긋는다 — 보기에서 dst_deprecated)
        후보 7 — part/1(같은 이름 둘) · part/4(구분기호만 다름) · part/12 · part/13(「pkg\\pkg1」 을 품는다) · part/16 · part/17 · part/19(SUBPKG)
        못 붙임 10 — 사라진 행(Geom\\솔리드)과 그만 쓴 후보(SUBPBA)는 보지 않는다
  소견  규칙 1(finding/3 — 제목이 이름과 같다) · 후보 1(finding/18 — 「Motor」 를 품는다) · 못 붙임 20
  캠페인 규칙 1(drop_all_angle — 우리 별칭)
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest
import ulid
from sqlalchemy import delete, select

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import (SOURCE_HUB, ImpactCase, ImpactReport, OntoAlias, OntoObject, OntoPreviousKey, OntoRelation,
                        Session, SessionFile, User)
from app.modules.ontology import services as onto_svc
from app.modules.reports import bridges as br
from app.modules.reports import services as svc
from app.reports import onto_package as op
from app.runner import sp_core
from app.shared import security, storage

ON_SESSION_LOOP = pytest.mark.asyncio(loop_scope="session")     # DB 픽스처와 같은 루프 — 순수 시험에는 달지 않는다
FIX = Path(__file__).with_name("fixtures") / "cae_package_v14_min.json"
TAG = "cae-bridge-test"         # 우리 별칭 행의 note — 이 시험이 넣은 것만 지운다

# (type, key, label, status, deleted, aliases)
MIRROR = [
    ("part", "cbt:pcb", "PCB\\PCB", "active", False, None),
    ("part", "Display\\Display", "디스플레이", "active", False, None),
    ("part", "cbt:motor", "모터", "active", False, ["PKG\\Motor"]),
    ("part", "cbt:bond", "본드", "active", False, None),
    ("part", "cbt:wall", "벽", "active", False, None),
    ("part", "cbt:metal-a", "Front\\Metal", "active", False, None),
    ("part", "cbt:metal-b", "Front\\Metal", "active", False, None),
    ("part", "cbt:pkg1", "pkg\\pkg 1", "active", False, None),
    ("part", "cbt:subpkg", "SUBPKG", "active", False, None),
    ("part", "cbt:geom", "Geom\\솔리드", "active", True, None),
    ("part", "cbt:part23", "Part 23", "deprecated", False, None),
    ("part", "cbt:subpba", "SUBPBA", "deprecated", False, None),
    ("failure_mode", "cbt:fm-shock", "Part 2 (Front\\Wall): peak 0.65 MG", "active", False, None),
    ("failure_mode", "cbt:fm-motor", "Motor", "active", False, None),
    ("analysis_method", "cbt:am-drop", "낙하 해석", "active", False, None),
]
EXTRA = [("part", "cbt:geom2"), ("part", "cbt:frame-live"), ("part", "cbt:frame-old"), ("part", "cbt:battery"),
         ("part", "cbt:frame-live2")]                                                           # 시험 도중 넣는 행
ALIASES = [("part", "Bond\\Bond", "cbt:bond"), ("analysis_method", "drop_all_angle", "cbt:am-drop")]
PREVIOUS = [("part", "Front\\Wall", "cbt:wall")]

EXPECT = {"rule": 8, "human": 0, "stale": 0, "renamed": 0, "candidates": 8, "unmatched": 30, "unnamed": 0}
EXPECT_BY = {"cae_campaign": {"objects": 1, "rule": 1, "human": 0, "stale": 0, "renamed": 0, "candidates": 0, "unmatched": 0,
                              "unnamed": 0},
             "cae_part": {"objects": 23, "rule": 6, "human": 0, "stale": 0, "renamed": 0, "candidates": 7, "unmatched": 10,
                          "unnamed": 0},
             "cae_finding": {"objects": 22, "rule": 1, "human": 0, "stale": 0, "renamed": 0, "candidates": 1, "unmatched": 20,
                             "unnamed": 0}}
RULES = {"campaign": ("follows_method", "cbt:am-drop", "alias"), "part/2": ("maps_to", "cbt:wall", "previous_key"),
         "part/3": ("maps_to", "cbt:pcb", "label"), "part/18": ("maps_to", "cbt:motor", "hub_alias"),
         "part/20": ("maps_to", "cbt:bond", "alias"), "part/21": ("maps_to", "Display\\Display", "key"),
         "part/23": ("maps_to", "cbt:part23", "label"), "finding/3": ("indicates", "cbt:fm-shock", "label")}
CANDIDATES = {"part/1": ["cbt:metal-a", "cbt:metal-b"], "part/4": ["cbt:pkg1"], "part/12": ["cbt:pkg1"],
              "part/13": ["cbt:pkg1"], "part/16": ["cbt:subpkg"], "part/17": ["cbt:subpkg"], "part/19": ["cbt:subpkg"],
              "finding/18": ["cbt:fm-motor"]}


def _pkg() -> dict:
    return json.loads(FIX.read_text(encoding="utf-8"))


def _raw(pkg: dict) -> bytes:
    return json.dumps(pkg, ensure_ascii=False).encode("utf-8")


def _without_finding(pkg: dict, key: str) -> dict:
    """소견 하나를 뺀 꾸러미 — 소견은 아무 칸도 가리키지 않으므로 그 행과 finding_about 줄만 빼면 검사를 통과한다."""
    pkg["objects"] = [o for o in pkg["objects"] if not (o["type"] == "cae_finding" and o["key"] == key)]
    pkg["relations"] = [r for r in pkg["relations"] if r["src"] != ["cae_finding", key]]
    return pkg


async def _clean_mirror(db) -> None:
    for t, k in [(m[0], m[1]) for m in MIRROR] + EXTRA:
        await db.execute(delete(OntoObject).where(OntoObject.type_slug == t, OntoObject.key == k,
                                                  OntoObject.report_id.is_(None)))
    await db.execute(delete(OntoAlias).where(OntoAlias.note == TAG))
    for t, old, _ in PREVIOUS:
        await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.type_slug == t, OntoPreviousKey.old_key == old))
    await db.commit()


async def _mirror(db) -> None:
    await _clean_mirror(db)
    for t, k, label, st, gone, aliases in MIRROR:
        db.add(OntoObject(type_slug=t, key=k, label=label, status=st, deleted=gone, source=SOURCE_HUB, report_id=None,
                          properties={"aliases": aliases} if aliases else {}))
    for t, alias, key in ALIASES:
        db.add(OntoAlias(type_slug=t, alias=alias, key=key, source="manual", confirmed_by="test", note=TAG))
    for t, old, key in PREVIOUS:
        db.add(OntoPreviousKey(type_slug=t, old_key=old, key=key))
    await db.commit()


_CREATED: list[int] = []      # 이 시험이 만든 사용자 id — 정리는 ORM 객체가 아니라 이 수로 한다(되감긴 세션의 객체는 만료돼 못 읽는다)
_HOMES: list[Path] = []       # 그 사용자의 저장 자리(`storage/<사용자 id>`) — 만들 때 없던 것만 적고, 정리는 적힌 자리만 지운다


async def _make(db, *, admin: bool = False, with_report: bool = True, shared: str | None = None):
    u = User(email=f"cbt_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"),
             is_active=True, is_system_admin=admin)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    _CREATED.append(u.id)
    home = storage.abs_path(str(u.id))
    if not home.exists():       # 이미 있던 자리는 이 시험이 만든 것이 아니다 — 적지 않는다(지우지 않는다)
        _HOMES.append(home)
    if not with_report:
        return u, None
    pkg = _pkg()
    sid = ulid.new().str
    # 세션 자리는 진짜 꼴로 — 꾸러미 파일 행의 rel_path 와 디스크 자리가 같아야 지운 파일을 디스크에서도 본다
    s = Session(id=sid, user_id=u.id, name="cbt", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.flush()
    html = SessionFile(session_id=s.id, filename="report.html", rel_path=f"{s.storage_path}/report.html", kind="input",
                       size_bytes=1, sha256=pkg["source"]["html"]["sha256"])
    db.add(html)
    await db.flush()
    rep = ImpactReport(id=ulid.new().str, session_id=s.id, user_id=u.id, kind="sphere", n_cases=2,
                       source_file_id=html.id, label="다리 시험", shared_affiliation=shared)
    db.add(rep)
    await db.flush()
    for o in pkg["objects"]:
        if o["type"] == "cae_run":
            db.add(ImpactCase(report_id=rep.id, case_key=o["properties"]["case_key"],
                              identity={"angle": {"name": o["label"]}}))
    await db.commit()
    return u, rep


async def _drop(db, *users):
    """만든 사용자를 지운다(세션 · 리포트 · 행 · 선은 FK 로 함께). 시험이 깨져 세션이 되감겼어도 지우도록 먼저 되감고 id 로 지운다.
    그 사용자의 저장 자리(`_HOMES`)도 지운다 — 행만 지우면 시험이 놓은 꾸러미 · 리포트 파일이 `platform/storage` 에 남았다(검토 3차 11-14
    결함 15)."""
    await db.rollback()
    ids, _CREATED[:] = list(_CREATED), []
    homes, _HOMES[:] = list(_HOMES), []
    for uid in ids:
        await db.execute(delete(User).where(User.id == uid))
    await db.commit()
    for home in homes:
        shutil.rmtree(home, ignore_errors=True)


@pytest.fixture
async def mirror(db):
    await _mirror(db)
    try:
        yield
    finally:
        await _clean_mirror(db)


async def _lines(db, rid: str) -> dict[tuple[str, str], OntoRelation]:
    rows = (await db.execute(select(OntoRelation).where(
        OntoRelation.report_id == rid, OntoRelation.relation.in_(br.relations())))).scalars().all()
    return {(r.src_key.removeprefix(f"{rid}/"), r.dst_key): r for r in rows}


def _flat(counts: dict) -> dict:
    return {k: counts[k] for k in EXPECT}


# ── 순수 — 정확 · 후보 규칙 ────────────────────────────────────────────────────────────────

def _pool(**kw) -> br._Pool:
    """순수 시험용 거울 — `quiet` 은 그만 씀(deprecated) key(진짜 `_pool` 처럼 후보용 이름에서 뺀다)."""
    p = br._Pool()
    p.quiet.update(kw.get("quiet", ()))
    for key, label in kw.get("objs", {}).items():
        p.labels[key] = label
        for how, text in (("key", key), ("label", label)):
            p.exact.setdefault(text, {}).setdefault(key, set()).add(how)
            if key not in p.quiet:
                p.names.append((key, br.normalize(text), how))
    p.ours.update(kw.get("ours", {}))
    p.stray.update(kw.get("stray", {}))
    return p


def test_exact_is_the_task_link_rule_strip_only():
    """「정확」 의 견줌은 과제 잇기(resolve_task)와 같다 — 앞뒤 공백만 걷는다. 대소문자 · 구분기호가 다르면 정확이 아니라 후보다.
    견주는 칸은 다르다(다리는 이름도 온전한 칸 · 과제 잇기는 이름만으로 잇지 않는다 — bridges 머리말)."""
    p = _pool(objs={"Q1": "PCB Main"})
    assert br.match(p, "  PCB Main ")["verdict"] == "rule"
    got = br.match(p, "pcb-main")
    assert got["verdict"] == "candidates" and got["options"][0]["key"] == "Q1"
    assert got["options"][0]["why"] == br._WHY_SAME["label"]


def test_exact_sources_that_disagree_are_candidates_not_a_line():
    """우리 별칭은 Q2 인데 다른 객체 Q1 의 이름이 같은 글이면 「정확히 하나」 가 아니다 — 어느 쪽도 정하지 않고 둘 다 후보로 낸다.
    별칭이 먼저라 Q2 로 긋던 것을 뒤집었다(검토 11-11 · 과제 잇기도 같은 규칙으로 바뀐다)."""
    p = _pool(objs={"Q1": "Bracket", "Q2": "브래킷"}, ours={"Bracket": "Q2"})
    got = br.match(p, "Bracket")
    assert got["verdict"] == "candidates" and "key" not in got
    assert [(o["key"], o["why"]) for o in got["options"]] == [("Q1", f"{br._WHY_MANY}(이름)"), ("Q2", f"{br._WHY_MANY}(우리 별칭)")]


def test_exact_sources_that_agree_draw_one_line_named_by_the_strongest():
    """여러 칸이 **같은** 객체를 가리키면 하나다 — 규칙 선이고, 맞은 칸은 우리 별칭 > key > 이름 > 허브 별칭 > 옛 key 차례로 하나를 적는다."""
    p = _pool(objs={"Q1": "Bracket"}, ours={"Bracket": "Q1"})
    got = br.match(p, "Bracket")
    assert (got["verdict"], got["key"], got["matched_by"]) == ("rule", "Q1", "alias")
    assert br.match(_pool(objs={"Q1": "Q1"}), "Q1")["matched_by"] == "key", "key 와 이름이 같은 글이면 key"


def test_several_exact_matches_are_candidates_not_a_line():
    p = _pool(objs={"Q1": "Frame", "Q2": "Frame"})
    got = br.match(p, "Frame")
    assert got["verdict"] == "candidates" and "key" not in got
    assert [(o["key"], o["why"]) for o in got["options"]] == [("Q1", f"{br._WHY_MANY}(이름)"), ("Q2", f"{br._WHY_MANY}(이름)")]


def test_containment_needs_two_characters_and_ranks_longer_first():
    p = _pool(objs={"Q1": "A", "Q2": "PKG", "Q3": "SUBPKG"})
    got = br.match(p, "PKG\\SUBPKG2")
    assert [o["key"] for o in got["options"]] == ["Q3", "Q2"], "길게 품은 것이 먼저 · 한 글자는 아무 글에나 걸려 보지 않는다"
    assert br.match(p, "")["verdict"] == "unnamed" and br.match(p, None)["verdict"] == "unnamed"
    assert br.match(p, "ZZZ")["verdict"] == "unmatched"


def test_candidates_are_capped_with_the_rest_counted():
    p = _pool(objs={f"Q{i}": f"Frame{i}" for i in range(8)})
    got = br.match(p, "frame")
    assert len(got["options"]) == br.CANDIDATES_PER_OBJECT and got["more"] == 8 - br.CANDIDATES_PER_OBJECT


def test_live_objects_decide_and_a_deprecated_one_counts_only_when_none_matches():
    """살아 있는 객체가 정한다(사용자 결정 11-12) — 검토 다섯 꼴과 「살아 있는 것이 후보로만 맞음」.
    ① 살아 있는 A · 그만 쓴 D 가 같은 이름 → A 로 선(그만 쓴 것은 막지 못한다) ② 우리 별칭 X → 살아 있는 K, 그만 쓴 D 의 이름이 X → K 로 선
    ③ 우리 별칭 X → 그만 쓴 D, 살아 있는 A 의 이름이 X → 엇갈림(후보 A, 까닭에 별칭의 끝이 그만 썼다) ④ 그만 쓴 것만 둘 → 못 붙임
    ⑤ 그만 쓴 것만 하나 → 선(`deprecated` — 보기가 그 끝을 표시한다) ⑥ 그만 쓴 것 하나가 글자 그대로 맞아도 살아 있는 것이 후보로라도
    맞으면 그만 쓴 것은 세지 않는다(살아 있는 것이 하나도 안 맞을 때만)."""
    a = br.match(_pool(objs={"A": "Frame", "D": "Frame"}, quiet={"D"}), "Frame")
    assert (a["verdict"], a["key"], a["matched_by"], a.get("deprecated")) == ("rule", "A", "label", None)
    b = br.match(_pool(objs={"K": "케이", "D": "Bracket"}, ours={"Bracket": "K"}, quiet={"D"}), "Bracket")
    assert (b["verdict"], b["key"], b["matched_by"], b.get("deprecated")) == ("rule", "K", "alias", None)
    c = br.match(_pool(objs={"A": "Bracket", "D": "디"}, ours={"Bracket": "D"}, quiet={"D"}), "Bracket")
    assert c["verdict"] == "candidates" and "key" not in c
    assert [(o["key"], o["why"]) for o in c["options"]] == [("A", br._WHY_GONE_ALIAS.format(key="D") + "(이름)")]
    d = br.match(_pool(objs={"D1": "Frame", "D2": "Frame"}, quiet={"D1", "D2"}), "Frame")
    assert (d["verdict"], d["options"]) == ("unmatched", [])
    e = br.match(_pool(objs={"D": "Frame"}, quiet={"D"}), "Frame")
    assert (e["verdict"], e["key"], e["matched_by"], e["deprecated"]) == ("rule", "D", "label", True)
    f = br.match(_pool(objs={"D": "Frame", "L": "frame"}, quiet={"D"}), "Frame")
    assert f["verdict"] == "candidates" and [o["key"] for o in f["options"]] == ["L"], f
    g = br.match(_pool(objs={"D": "디"}, ours={"Bracket": "D"}, quiet={"D"}), "Bracket")
    assert (g["verdict"], g["key"], g["matched_by"], g["deprecated"]) == ("rule", "D", "alias", True), "별칭만 있고 살아 있는 맞음이 없다"


def test_a_stray_alias_never_draws_a_line_and_its_end_leads_the_candidates():
    """따라갈 곳 없는 우리 별칭(끝이 지워짐 · 받은 적 없음 · 옮김)이 걸린 글은 어느 갈래에서도 규칙 선이 안 된다 — 사람이 그 글을 그 객체로
    정했다는 기록이다. 그 끝은 까닭 · `dst_state` 와 함께 후보 맨 앞이다(사용자 결정 D10 ① — 예전엔 후보로 내지 않아 ① ③ 이 까닭 없는
    못 붙임이었다). ① 그만 쓴 객체 하나만 글자 그대로 맞음 → 별칭의 끝만 후보(별칭이 없으면 그 객체로 선이다 — 검토 3차 13a) ② 살아 있는
    객체가 글자 그대로 맞음 → 별칭의 끝 · 그 객체(까닭에 별칭의 끝) ③ 아무것도 안 맞음 → 별칭의 끝만 ④ 살아 있는 객체가 느슨하게만 맞음 →
    별칭의 끝 · 느슨한 것. 응답의 규칙 설명(`RULE_TEXT`)이 이 꼴을 말한다 — 동작을 바꾸면 그 글도 함께 바꾼다."""
    stray = {"Frame": "GONE"}
    dead = ("GONE", br._WHY_DEAD_END.format(key="GONE", said="받은 적이 없습니다"), "unknown")

    def opts(m):
        return [(o["key"], o["why"], o.get("dst_state")) for o in m["options"]]
    a = br.match(_pool(objs={"D": "Frame"}, quiet={"D"}, stray=stray), "Frame")
    assert a["verdict"] == "candidates" and "key" not in a and opts(a) == [dead], a
    assert br.match(_pool(objs={"D": "Frame"}, quiet={"D"}), "Frame")["verdict"] == "rule", "별칭이 없으면 그만 쓴 하나로 선이다"
    b = br.match(_pool(objs={"A": "Frame"}, stray=stray), "Frame")
    assert b["verdict"] == "candidates" and "key" not in b
    assert opts(b) == [dead, ("A", br._WHY_STRAY.format(key="GONE") + "(이름)", None)], b
    c = br.match(_pool(objs={"Z": "Other"}, stray=stray), "Frame")
    assert c["verdict"] == "candidates" and opts(c) == [dead], c
    d = br.match(_pool(objs={"L": "frame"}, stray=stray), "Frame")
    assert d["verdict"] == "candidates" and opts(d) == [dead, ("L", br._WHY_SAME["label"], None)], d
    assert "따라갈 곳이 없으면(지워짐 · 받은 적 없음 · 옮김) 그 글로는 규칙 선을 긋지 않고 그 끝을 까닭 · dst_state 와 함께 후보 맨 " \
           "앞에 냅니다" in br.RULE_TEXT, "규칙 설명이 별칭의 끝을 말하지 않는다"
    many = _pool(objs={f"F{i}": f"Frame {i}" for i in range(9)}, stray=stray)
    e = br.match(many, "Frame")
    assert len(e["options"]) == br.CANDIDATES_PER_OBJECT and e["options"][0]["key"] == "GONE" and e["more"] == 9 - 4, e


@ON_SESSION_LOOP
async def test_a_deprecated_object_never_vetoes_a_live_match_nor_becomes_a_candidate(db, mirror):
    """진짜 거울로 — 살아 있는 「CBT Frame」 하나와 그만 쓴 같은 이름이 있으면 살아 있는 것으로 긋는다(예전에는 둘이 맞아 후보였다).
    우리 별칭이 그만 쓴 쪽을 가리키면 엇갈림(살아 있는 것을 후보로 · 까닭). 살아 있는 것이 둘이면 후보에 그만 쓴 것은 없다(10-30 결정)."""
    db.add_all([OntoObject(type_slug="part", key="cbt:frame-live", label="CBT Frame", status="active", source=SOURCE_HUB),
                OntoObject(type_slug="part", key="cbt:frame-old", label="CBT Frame", status="deprecated", source=SOURCE_HUB)])
    await db.commit()
    got = br.match(await br._pool(db, "part"), "CBT Frame")
    assert (got["verdict"], got["key"], got["matched_by"]) == ("rule", "cbt:frame-live", "label") and not got.get("deprecated")
    alias = OntoAlias(type_slug="part", alias="CBT Frame", key="cbt:frame-old", source="manual", confirmed_by="test", note=TAG)
    db.add(alias)
    await db.commit()
    got = br.match(await br._pool(db, "part"), "CBT Frame")
    assert got["verdict"] == "candidates" and [(o["key"], o["why"]) for o in got["options"]] == [
        ("cbt:frame-live", br._WHY_GONE_ALIAS.format(key="cbt:frame-old") + "(이름)")], got
    await db.delete(alias)
    db.add(OntoObject(type_slug="part", key="cbt:frame-live2", label="CBT Frame", status="active", source=SOURCE_HUB))
    await db.commit()
    got = br.match(await br._pool(db, "part"), "CBT Frame")
    assert got["verdict"] == "candidates" and [o["key"] for o in got["options"]] == ["cbt:frame-live", "cbt:frame-live2"], got


def test_the_code_names_the_calling_properties_and_the_vocabulary_has_them():
    """끝 타입 · 카디널리티는 정의 파일에서 읽는다 — 코드는 부르는 칸(차례)만 정한다. 마지막 칸(소견 제목)은 모든 받아들인 판에 있어야
    하고(옛 꾸러미도 부를 수 있다), 앞 칸(소견 고장 종류)은 정본에 있어야 한다."""
    got = br.bridges()
    assert {t: (b.relation, b.dst_type, b.cardinality) for t, b in got.items()} == {
        "cae_campaign": ("follows_method", "analysis_method", "many_to_one"),
        "cae_part": ("maps_to", "part", "many_to_one"),
        "cae_finding": ("indicates", "failure_mode", "many_to_many")}
    assert {t: b.name_props for t, b in got.items()} == {
        "cae_campaign": ("scenario_kind",), "cae_part": ("name",), "cae_finding": ("failure_mode", "title")}
    for sha in op.ACCEPTED:
        types = {t["slug"]: {p["key"] for p in t["properties"]} for t in op.vocabulary(sha)["types"]}
        for t, b in got.items():
            assert b.name_props[-1] in types[t], (sha[:12], t, b.name_props)
            if op.ACCEPTED[sha] == op.CANONICAL:
                assert set(b.name_props) <= types[t], (t, b.name_props)
    # 규칙 선의 부른 칸(matched_from)은 부르는 칸이 여럿인 다리(소견 indicates)에만 있다 — 정의 파일의 그 관계가 같은 값 목록으로 적고,
    # 칸이 하나인 다리(공유 블록 maps_to 포함)에는 없다
    core = {r["slug"]: r for r in json.loads((op.VOCAB_DIR / br.CORE_DEFS).read_text(encoding="utf-8"))["relation_types"]}
    declared = {b.relation: next((p for p in core[b.relation].get("properties") or [] if p["key"] == "matched_from"), None)
                for b in got.values()}
    assert {r: (p or {}).get("enum_options") for r, p in declared.items()} == {
        "follows_method": None, "maps_to": None, "indicates": ["failure_mode", "title"]}, declared
    assert declared["indicates"]["data_type"] == "enum"


# ── 붙이기 — 실물 v14 와 거울 픽스처 ───────────────────────────────────────────────────────

@ON_SESSION_LOOP
async def test_attaching_v14_draws_exact_lines_and_lists_candidates(db, mirror):
    u, rep = await _make(db)
    try:
        got = await svc.attach_ontology(db, rep, FIX.read_bytes(), filename="report.ontology.json")
        b = got["bridges"]
        assert _flat(b) == EXPECT and b["by_type"] == EXPECT_BY, b
        assert b["mirror"] == {"analysis_method": 1, "part": 11, "failure_mode": 2} and not b["notes"]
        assert _flat(rep.ontology["bridges"]) == EXPECT, "리포트 요약(ontology)에도 같은 셈"

        lines = await _lines(db, rep.id)
        assert {k[0]: (r.relation, k[1], r.properties["matched_by"]) for k, r in lines.items()} == RULES
        assert all(r.properties["basis"] == "rule" and r.source == "dynaforge" for r in lines.values())
        assert lines[("part/18", "cbt:motor")].properties["matched_text"] == "PKG\\Motor"
        assert {k[0]: r.properties.get("matched_from") for k, r in lines.items()} == {k: "title" if k == "finding/3" else None
                                                                                     for k in RULES}, \
            "고장 종류가 없는 소견은 제목으로 불렀다 — 부른 칸은 소견 선에만 적는다"
        assert not [k for k in lines if k[0] == "part/1"], "같은 이름이 둘이면 선이 아니라 후보다"

        view = (await svc.ontology_view(db, rep))["bridges"]
        assert {c["src_key"]: [o["key"] for o in c["options"]] for c in view["candidates"]} == CANDIDATES
        one = next(c for c in view["candidates"] if c["src_key"] == "part/1")
        assert {o["why"] for o in one["options"]} == {f"{br._WHY_MANY}(이름)"} and one["name"] == "Front\\Metal"
        assert view["unmatched"]["cae_part"] == ["part/5", "part/6", "part/7", "part/8", "part/9", "part/10", "part/11",
                                                 "part/14", "part/15", "part/22"]
        assert len(view["unmatched"]["cae_finding"]) == 20 and view["stale"] == [] and "drift" not in view
        assert [ln["src_key"] for ln in view["lines"]] == ["campaign", "part/2", "part/3", "part/18", "part/20", "part/21",
                                                           "part/23", "finding/3"]
        ln = next(x for x in view["lines"] if x["src_key"] == "part/3")
        assert (ln["dst_label"], ln["dst_active"], ln["src_label"], ln["basis"]) == ("PCB\\PCB", True, "PCB\\PCB", "rule")
        assert {x["src_key"]: x["dst_deprecated"] for x in view["lines"]} == {k: k == "part/23" for k in RULES}, \
            "그만 쓴 끝으로 그은 선(part/23 → cbt:part23)만 표시한다"
        assert {x["src_key"]: x.get("matched_from") for x in view["lines"]} == {k: "title" if k == "finding/3" else None
                                                                               for k in RULES}, "보기의 선도 부른 칸을 보인다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_empty_mirror_says_why_nothing_links(db):
    """dev 처럼 세 타입을 받지 않은 박스 — 못 붙였다고만 하지 않고 까닭(받을 타입)을 말한다."""
    await _clean_mirror(db)
    u, rep = await _make(db)
    try:
        got = (await svc.attach_ontology(db, rep, FIX.read_bytes()))["bridges"]
        if any(got["mirror"].values()):
            pytest.skip(f"dev 거울에 다리 끝 타입이 있다 — {got['mirror']}")
        assert got["rule"] == got["candidates"] == 0 and got["unmatched"] == 46
        assert len(got["notes"]) == 3 and all("KOORM_SP_CORE_TYPES" in n for n in got["notes"])
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_reattaching_keeps_human_lines_and_redraws_rule_lines(db, mirror):
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        a = await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="owner@x", note="같은 이름 둘 중 앞")
        f = await br.confirm(db, rep, src_key="finding/18", dst_key="cbt:fm-motor", by="owner@x")
        o = await br.confirm(db, rep, src_key="part/3", dst_key="cbt:subpkg", by="owner@x")
        await db.commit()
        assert a["ok"] and f["ok"] and o["ok"] and o["replaced_rule"] == ["cbt:pcb"], o
        assert _flat(o["bridges"]) == {**EXPECT, "rule": 7, "human": 3, "candidates": 6}, "part/3 은 사람이 이겼다(다대일)"
        before = await _lines(db, rep.id)
        human_ids = {k: r.id for k, r in before.items() if r.properties["basis"] == "human"}
        assert set(human_ids) == {("part/1", "cbt:metal-a"), ("finding/18", "cbt:fm-motor"), ("part/3", "cbt:subpkg")}
        assert ("part/3", "cbt:pcb") not in before

        # 거울이 바뀐다 — key 로 잇던 부품이 사라지고, 사라졌던 이름이 새 행으로 온다
        gone = (await db.execute(select(OntoObject).where(OntoObject.type_slug == "part",
                                                         OntoObject.key == "Display\\Display"))).scalar_one()
        gone.deleted = True
        db.add(OntoObject(type_slug="part", key="cbt:geom2", label="Geom\\솔리드", status="active", source=SOURCE_HUB))
        await db.commit()
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert view["drift"]["add"] == [{"relation": "maps_to", "src_key": "part/22", "dst_key": "cbt:geom2"}]
        assert view["drift"]["drop"] == [{"relation": "maps_to", "src_key": "part/21", "dst_key": "Display\\Display"}]

        same = await svc.attach_ontology(db, rep, FIX.read_bytes())       # 같은 바이트 — 행은 그대로, 다리는 다시
        want = {**EXPECT, "rule": 7, "human": 3, "candidates": 6}
        assert same["already"] is True and _flat(same["bridges"]) == want, same["bridges"]
        pkg = _pkg()
        pkg["_note"] = str(pkg.get("_note") or "") + " (다시 낸 판)"
        again = await svc.attach_ontology(db, rep, _raw(pkg))              # 다른 바이트 — 행을 통째로 바꾼다
        assert again["already"] is False and _flat(again["bridges"]) == want, again["bridges"]

        after = await _lines(db, rep.id)
        assert {k: r.id for k, r in after.items() if r.properties["basis"] == "human"} == human_ids, "사람 선은 그 행 그대로"
        kept = after[("part/1", "cbt:metal-a")].properties
        assert (kept["decided_by"], kept["note"], kept["src_label"]) == ("owner@x", "같은 이름 둘 중 앞", "Front\\Metal")
        assert ("part/22", "cbt:geom2") in after and ("part/21", "Display\\Display") not in after, "규칙 선은 다시 지었다"
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert "drift" not in view and view["stale"] == []
        assert {x["src_key"] for x in view["lines"] if x["basis"] == "human"} == {"part/1", "part/3", "finding/18"}
        assert not [c for c in view["candidates"] if c["src_key"] in ("part/1", "finding/18")], "사람 선이 있으면 후보를 안 낸다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_whose_object_was_renamed_is_kept_and_shown_as_drift(db, mirror):
    """같은 key 의 해석 객체 이름이 다시 반입에서 바뀌면(part/3 「PCB\\PCB」 → 「Battery\\Cell」) 사람 선은 남고 규칙은 그 파트를 그대로
    건너뛰지만, 조용히 따라가지 않는다 — 확정 때 남긴 이름(src_label)과 지금 이름이 다르다고 셈 · 보기의 drift 에 낸다(검토 11-11 P7)."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        got = await br.confirm(db, rep, src_key="part/3", dst_key="cbt:subpkg", by="o")
        await db.commit()
        assert got["ok"] and got["line"]["src_label"] == "PCB\\PCB"
        line_id = (await _lines(db, rep.id))[("part/3", "cbt:subpkg")].id
        db.add(OntoObject(type_slug="part", key="cbt:battery", label="Battery\\Cell", status="active", source=SOURCE_HUB))
        await db.commit()                     # 새 이름과 글자 그대로 맞는 코어 부품 — 규칙이 사람 선을 이기면 이리로 긋는다
        pkg = _pkg()
        for o in pkg["objects"]:
            if o["type"] == "cae_part" and o["key"] == "part/3":
                o["label"] = o["properties"]["name"] = "Battery\\Cell"
        res = await svc.attach_ontology(db, rep, _raw(pkg))
        b = res["bridges"]
        assert (b["human"], b["renamed"], b["stale"]) == (1, 1, 0) and b["by_type"]["cae_part"]["renamed"] == 1, b
        assert "이름 바뀐 사람 선 1" in br.brief(b)
        lines = await _lines(db, rep.id)
        assert lines[("part/3", "cbt:subpkg")].id == line_id, "사람 선은 그 행 그대로"
        assert not [k for k in lines if k[0] == "part/3" and k[1] != "cbt:subpkg"], "사람 선이 이긴다 — 새 이름으로 규칙 선을 긋지 않는다"
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert view["drift"]["renamed"] == [{"relation": "maps_to", "src_key": "part/3", "dst_key": "cbt:subpkg",
                                             "src_label_then": "PCB\\PCB", "src_label_now": "Battery\\Cell"}]
        assert "add" not in view["drift"] and "drop" not in view["drift"] and view["drift"]["note"]
        ln = next(x for x in view["lines"] if x["src_key"] == "part/3")
        assert (ln["basis"], ln["src_label"], ln["renamed_from"]) == ("human", "Battery\\Cell", "PCB\\PCB")
        assert view["stale"] == [] and view["counts"]["renamed"] == 1
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_whose_object_disappears_is_kept_as_stale(db, mirror):
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        got = await br.confirm(db, rep, src_key="finding/22", dst_key="cbt:fm-shock", by="owner@x")   # 후보가 아니어도 타입이 맞으면
        await db.commit()
        assert got["ok"] and got["line"]["basis"] == "human"
        title = next(o["label"] for o in _pkg()["objects"] if o["key"] == "finding/22")

        res = await svc.attach_ontology(db, rep, _raw(_without_finding(_pkg(), "finding/22")))
        assert res["counts"]["loaded"]["cae_finding"] == 21
        assert (res["bridges"]["stale"], res["bridges"]["human"]) == (1, 0), res["bridges"]
        assert res["bridges"]["by_type"]["cae_finding"]["stale"] == 1
        assert ("finding/22", "cbt:fm-shock") in await _lines(db, rep.id), "끊긴 사람 선은 지우지 않는다"
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert [(s["src_key"], s["dst_key"], s["basis"], s["src_label"]) for s in view["stale"]] == [
            ("finding/22", "cbt:fm-shock", "human", title)], "사라진 객체의 이름은 확정 때 남긴 것으로 보인다"
        assert not [x for x in view["lines"] if x["src_key"] == "finding/22"]

        gone = await br.remove(db, rep, src_key="finding/22", dst_key="cbt:fm-shock")
        await db.commit()
        assert gone["ok"] and gone["was_stale"] is True and gone["bridges"]["stale"] == 0
        assert ("finding/22", "cbt:fm-shock") not in await _lines(db, rep.id)
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_types_and_conflicts_are_refused(db, mirror):
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())

        async def refused(**kw) -> tuple[int, str, str]:
            got = await br.confirm(db, rep, by="owner@x", **kw)
            await db.commit()           # 거절은 아무것도 안 바꾼다 — 잠금만 푼다(되감으면 행 객체가 만료돼 async 에서 못 읽는다)
            assert not got["ok"], got
            return got["status"], got["error"], got["detail"]

        st, err, why = await refused(src_key="part/5", dst_key="cbt:fm-shock")
        assert (st, err) == (422, "wrong_type") and "failure_mode" in why and "part 에만" in why
        assert (await refused(src_key="part/5", dst_key="cbt:pcb", dst_type="failure_mode"))[:2] == (422, "wrong_type")
        assert (await refused(src_key="part/5", dst_key="cbt:pcb", relation="indicates"))[:2] == (422, "wrong_relation")
        st, err, why = await refused(src_key="contact/172", dst_key="cbt:pcb")
        assert (st, err) == (422, "no_bridge") and "maps_to" in why
        assert (await refused(src_key="part/999", dst_key="cbt:pcb"))[:2] == (404, "not_found")
        assert (await refused(src_key="part/5", dst_key="cbt:nope"))[:2] == (422, "not_in_mirror")
        assert (await refused(src_key="part/5", dst_key="cbt:geom"))[:2] == (422, "inactive")

        assert (await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="o"))["ok"]
        await db.commit()
        st, err, _ = await refused(src_key="part/1", dst_key="cbt:metal-b")
        assert (st, err) == (409, "already_bound"), "다대일 — 한 파트에 사람 선 하나(먼저 지운다)"
        again = await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="o")
        assert again["ok"] and again["already"] is True
        # 다대다 — 소견 하나에 사람 선 둘, 규칙 선과도 함께 선다
        assert (await br.confirm(db, rep, src_key="finding/3", dst_key="cbt:fm-motor", by="o"))["ok"]
        assert (await br.confirm(db, rep, src_key="finding/18", dst_key="cbt:fm-motor", by="o"))["ok"]
        both = await br.confirm(db, rep, src_key="finding/18", dst_key="cbt:fm-shock", by="o")
        await db.commit()
        assert both["ok"] and both["bridges"]["human"] == 4
        lines = await _lines(db, rep.id)
        assert lines[("finding/3", "cbt:fm-shock")].properties["basis"] == "rule", "다대다는 규칙 선이 사람 선 곁에 남는다"
        # 규칙 선과 같은 짝을 확정하면 그 선이 사람 선으로 오른다
        assert lines[("part/2", "cbt:wall")].properties["matched_by"] == "previous_key", "오르기 전에는 규칙이 적은 맞은 칸이 있다"
        up = await br.confirm(db, rep, src_key=f"{rep.id}/part/2", dst_key="cbt:wall", by="o")
        await db.commit()
        assert up["ok"] and up["promoted_rule"] is True
        raised = (await _lines(db, rep.id))[("part/2", "cbt:wall")].properties
        assert raised["basis"] == "human"
        # 오른 선에는 규칙이 적은 맞은 칸 · 글을 남기지 않는다(재검토 11-15 RF-C-2) — 정의의 설명이 「다른 근거 층에서는 비운다」 다.
        # 남기면 사람이 이은 선이 「옛 key 와 글자 그대로 맞았다」 고 말한다 — 그 뒤 이름이 바뀌어도 그 글이 그대로 따라다닌다
        assert sorted(raised) == ["basis", "decided_at", "decided_by", "src_label"], raised
        assert not {"matched_by", "matched_text"} & set(up["line"]) and up["line"]["decided_by"] == "o", up["line"]
        # 걷어도 잃는 것이 없다 — 그 사람 선을 지우면 규칙 선이 맞은 칸 · 글과 함께 다시 선다
        back = await br.remove(db, rep, src_key="part/2", dst_key="cbt:wall")
        await db.commit()
        again = (await _lines(db, rep.id))[("part/2", "cbt:wall")].properties
        assert back["ok"] and again == {"basis": "rule", "matched_by": "previous_key", "matched_text": "Front\\Wall"}, again

        no = await br.remove(db, rep, src_key="part/3", dst_key="cbt:pcb")
        assert (no["status"], no["error"]) == (409, "rule_line"), "규칙 선은 지우지 않는다"
        assert (await br.remove(db, rep, src_key="part/3", dst_key="cbt:nope"))["status"] == 404
        await db.commit()
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_broken_bridge_view_does_not_take_the_cae_view_down(db, monkeypatch):
    """다리 보기가 깨져도 파트 판정 · 하중 경로는 선다 — 붙이기가 다리 실패에 안 무너지는 것과 같은 자세."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())

        async def broken(*a, **kw):
            raise RuntimeError("거울 행 꼴이 이상하다")
        monkeypatch.setattr(br, "view", broken)
        view = await svc.ontology_view(db, rep)
        assert view["loaded"] and len(view["parts"]) == 23 and view["load_paths"]
        assert view["bridges"] == {"error": "RuntimeError: 거울 행 꼴이 이상하다"}
    finally:
        await _drop(db, u)


def _pause_in_plan(monkeypatch, who):
    """`who` 세션이 다리 계획에 들어서면(리포트 행 잠금을 쥔 채) 멈춘다 — 다른 길을 그 사이에 끼워 넣어 겹침을 만든다."""
    import asyncio
    paused, go = asyncio.Event(), asyncio.Event()
    orig = br.plan

    async def hook(dbx, report, **kw):
        if dbx is who and not go.is_set():
            paused.set()
            await go.wait()
        return await orig(dbx, report, **kw)
    monkeypatch.setattr(br, "plan", hook)
    return paused, go


@ON_SESSION_LOOP
async def test_a_reattach_during_a_confirm_does_not_deadlock(db, mirror, monkeypatch):
    """확정(B)이 리포트 행 잠금을 쥔 채 다리 계획에 멈춘 사이 새 꾸러미 붙이기(A)가 들어와도 교착이 없다(검토 11-11 P4).
    붙이기도 본 트랜잭션 처음에 같은 잠금을 먼저 잡는다 — 모든 길이 같은 차례로 잠근다. 고치기 전에는 A 가 선을 지운 뒤 FK 검사에서
    B 의 행 잠금을, B 는 규칙 선 지우기에서 A 를 기다려 교착이었다."""
    import asyncio

    from app.database import SessionLocal

    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        pkg = _pkg()
        pkg["_note"] = str(pkg.get("_note") or "") + " (확정과 겹쳐 다시 낸 판)"
        async with SessionLocal() as sa, SessionLocal() as sb:
            ra, rb = await sa.get(ImpactReport, rid), await sb.get(ImpactReport, rid)
            paused, go = _pause_in_plan(monkeypatch, sb)

            async def confirm():
                got = await br.confirm(sb, rb, src_key="part/1", dst_key="cbt:metal-a", by="o")
                await sb.commit()
                return got
            tb = asyncio.create_task(confirm())
            await asyncio.wait_for(paused.wait(), 15)
            ta = asyncio.create_task(svc.attach_ontology(sa, ra, _raw(pkg)))
            await asyncio.sleep(2.0)                      # A 가 막힐 자리까지 가게 둔다
            go.set()
            res = await asyncio.gather(asyncio.wait_for(tb, 40), asyncio.wait_for(ta, 40), return_exceptions=True)
            for s in (sa, sb):
                await s.rollback()
        assert not any(isinstance(x, BaseException) for x in res), res
        confirmed, attached = res
        assert confirmed["ok"] and attached["already"] is False and attached["bridges"]["human"] == 1, attached["bridges"]
        lines = await _lines(db, rid)
        assert lines[("part/1", "cbt:metal-a")].properties["basis"] == "human", "겹친 확정의 사람 선이 다시 붙이기를 넘어 남았다"
        assert _flat(attached["bridges"]) == {**EXPECT, "human": 1, "candidates": EXPECT["candidates"] - 1}
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_confirm_does_not_write_back_a_summary_read_before_a_reattach(db, mirror):
    """확정 요청이 리포트를 읽은 뒤 새 꾸러미가 붙고 다리까지 굳어도, 확정은 잠근 뒤 요약을 다시 읽고 쓴다 — 잠그기 전에 읽은 옛 요약
    (꾸러미 지문 · 파일)으로 새 요약을 덮지 않는다(검토 11-11 P5)."""
    from app.database import SessionLocal

    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        async with SessionLocal() as sb:
            rb = await sb.get(ImpactReport, rid)                 # 확정 요청이 먼저 리포트를 읽었다(옛 요약)
            pkg = _pkg()
            pkg["_note"] = str(pkg.get("_note") or "") + " (확정 전에 새로 낸 판)"
            new = await svc.attach_ontology(db, rep, _raw(pkg))  # 그사이 새 꾸러미가 붙고 다리까지 굳었다
            got = await br.confirm(sb, rb, src_key="part/1", dst_key="cbt:metal-a", by="o")
            await sb.commit()
            assert got["ok"], got
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert (stored["sha256"], stored["file_id"]) == (new["sha256"], new["file_id"]), "확정이 새 꾸러미 요약을 옛 값으로 덮었다"
        assert stored["bridges"]["human"] == 1
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_two_confirms_on_one_many_to_one_part_leave_one_human_line(db, mirror, monkeypatch):
    """양성 대조(검토 P6) — 다대일 파트에 사람 선 둘이 겹쳐 들어와도 잠금이 줄 세워 하나만 서고 다른 하나는 already_bound 다."""
    import asyncio

    from app.database import SessionLocal

    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        async with SessionLocal() as s1, SessionLocal() as s2:
            r1, r2 = await s1.get(ImpactReport, rid), await s2.get(ImpactReport, rid)
            paused, go = _pause_in_plan(monkeypatch, s1)

            async def one(s, r, dst):
                got = await br.confirm(s, r, src_key="part/1", dst_key=dst, by="o")
                await s.commit()
                return got
            t1 = asyncio.create_task(one(s1, r1, "cbt:metal-a"))
            await asyncio.wait_for(paused.wait(), 15)
            t2 = asyncio.create_task(one(s2, r2, "cbt:metal-b"))
            await asyncio.sleep(0.5)
            go.set()
            res = await asyncio.gather(asyncio.wait_for(t1, 30), asyncio.wait_for(t2, 30), return_exceptions=True)
        assert [(x.get("ok"), x.get("error")) for x in res] == [(True, None), (False, "already_bound")], res
        human = [k for k, r in (await _lines(db, rid)).items() if k[0] == "part/1" and r.properties["basis"] == "human"]
        assert human == [("part/1", "cbt:metal-a")]
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_deleting_the_report_takes_its_human_lines_with_it(db, mirror):
    """사람 선도 리포트의 것이다 — 리포트를 지우면 FK 로 함께 사라진다(지운 리포트를 가리키는 선이 남지 않는다 — 0019 의 교훈)."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="o")
        await db.commit()
        rid = rep.id
        assert len(await _lines(db, rid)) == 9
        await db.execute(delete(ImpactReport).where(ImpactReport.id == rid))
        await db.commit()
        assert await _lines(db, rid) == {}
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_bridge_lines_stay_out_of_the_public_ontology_views(db, mirror):
    """일반 보기(로그인한 누구나)의 코어 객체 선에 리포트의 다리 선이 새지 않는다 — 리포트 가시성(10-31 결정)."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    stranger, _ = await _make(db, with_report=False)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="o")
        await db.commit()
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: stranger
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True}
        async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            for key in ("cbt:pcb", "cbt:metal-a"):
                got = (await c.get(f"/api/v1/ontology/objects/part/{key}")).json()["data"]
                assert got["object"]["key"] == key and got["in"] == [], got["in"]
    finally:
        await _drop(db, u, stranger)


# ── REST — 사람 선 확정 · 지우기(리포트 주인 · 시스템 관리자, 사용자 결정 11-10) ─────────────────────

AFF = "CAEG"
SECRET = "cbt-gateway-secret"


def _aff_headers(email: str) -> dict:
    """게이트웨이가 찍은 소속 증명(app/shared/affiliation.py 의 v1 꼴) — 같은 소속 읽기 사용자를 만든다."""
    import hashlib
    import hmac
    import time
    exp = int(time.time()) + 600
    sig = hmac.new(SECRET.encode(), f"v1|{email.strip().lower()}|{AFF}|{exp}".encode(), hashlib.sha256).hexdigest()
    return {"X-Heax-User-Affiliation": AFF, "X-Heax-Aff-Proof": f"v1.{exp}.{sig}"}


def _client(app):
    import httpx
    from httpx import ASGITransport
    return httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://t")


@ON_SESSION_LOOP
async def test_only_the_owner_and_a_system_admin_confirm_or_delete(db, mirror, monkeypatch):
    from app.config import settings
    from app.main import create_app
    from app.shared.auth import get_current_user

    monkeypatch.setattr(settings, "heax_gateway_secret", SECRET)
    owner, rep = await _make(db, shared=AFF)
    reader, _ = await _make(db, with_report=False)
    stranger, _ = await _make(db, with_report=False)
    admin, _ = await _make(db, admin=True, with_report=False)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        app = create_app()
        url = f"/api/v1/reports/{rep.id}/cae/bridges"
        pick = {"src_key": "part/1", "dst_key": "cbt:metal-a", "dst_type": "part", "note": "앞의 것"}
        async with _client(app) as c:
            app.dependency_overrides[get_current_user] = lambda: reader
            seen = await c.get(f"/api/v1/reports/{rep.id}/cae", headers=_aff_headers(reader.email))
            assert seen.status_code == 200 and seen.json()["data"]["bridges"]["candidates"], "같은 소속은 다리 후보를 본다"
            assert seen.json()["data"]["can_edit_bridges"] is False, "같은 소속 읽기에는 확정 · 지우기 단추를 그리지 않는다"
            r = await c.post(url, json=pick, headers=_aff_headers(reader.email))
            assert r.status_code == 403 and "리포트 주인과 시스템 관리자" in r.json()["message"], r.text
            app.dependency_overrides[get_current_user] = lambda: stranger
            assert (await c.post(url, json=pick)).status_code == 404, \
                "소속이 다른(증명 없는) 사람 — 읽지도 못하니 리포트가 있다는 것도 알리지 않는다"

            app.dependency_overrides[get_current_user] = lambda: owner
            assert (await c.get(f"/api/v1/reports/{rep.id}/cae")).json()["data"]["can_edit_bridges"] is True
            r = await c.post(url, json=pick)
            assert r.status_code == 200, r.text
            got = r.json()["data"]
            assert got["line"]["basis"] == "human" and got["line"]["decided_by"] == owner.email and got["bridges"]["human"] == 1

            app.dependency_overrides[get_current_user] = lambda: reader
            r = await c.delete(url, params={"src_key": "part/1", "dst_key": "cbt:metal-a"}, headers=_aff_headers(reader.email))
            assert r.status_code == 403, r.text
            app.dependency_overrides[get_current_user] = lambda: admin
            r = await c.delete(url, params={"src_key": "part/1", "dst_key": "cbt:metal-a"})
            assert r.status_code == 200 and r.json()["data"]["bridges"]["human"] == 0, r.text
            r = await c.post(url, json={"src_key": "part/4", "dst_key": "cbt:pkg1"})
            assert r.status_code == 200 and r.json()["data"]["line"]["decided_by"] == admin.email, "관리자는 남의 리포트에도"
        lines = await _lines(db, rep.id)
        assert ("part/1", "cbt:metal-a") not in lines and lines[("part/4", "cbt:pkg1")].properties["basis"] == "human"
    finally:
        await _drop(db, owner, reader, stranger, admin)


@ON_SESSION_LOOP
async def test_the_bridge_decider_shows_in_full_only_to_the_report_owner(db, mirror, monkeypatch):
    """F-09 — 같은 소속으로 리포트를 읽는 사람은 사람 선을 확정한 사람(`decided_by`)을 이름 · 가린 이메일로 본다(이 시험의 사용자는
    이름이 없어 가린 이메일). 리포트 주인은 그대로다(관리자가 그은 선도). 끊긴 사람 선(stale)도 같다."""
    from app.config import settings
    from app.main import create_app
    from app.shared.auth import get_current_user
    from app.shared.identity import mask_email

    monkeypatch.setattr(settings, "heax_gateway_secret", SECRET)
    owner, rep = await _make(db, shared=AFF)
    reader, _ = await _make(db, with_report=False)
    admin, _ = await _make(db, admin=True, with_report=False)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        app = create_app()
        url = f"/api/v1/reports/{rep.id}/cae/bridges"
        async with _client(app) as c:
            app.dependency_overrides[get_current_user] = lambda: admin
            assert (await c.post(url, json={"src_key": "part/1", "dst_key": "cbt:metal-a"})).status_code == 200
            app.dependency_overrides[get_current_user] = lambda: owner
            assert (await c.post(url, json={"src_key": "finding/22", "dst_key": "cbt:fm-shock"})).status_code == 200
        await svc.attach_ontology(db, rep, _raw(_without_finding(_pkg(), "finding/22")))     # finding/22 의 선이 끊긴 선이 된다

        async def deciders(who, headers=None):
            app.dependency_overrides[get_current_user] = lambda: who
            async with _client(app) as c:
                r = await c.get(f"/api/v1/reports/{rep.id}/cae", headers=headers or {})
            assert r.status_code == 200, r.text
            b = r.json()["data"]["bridges"]
            return ({x["src_key"]: x["decided_by"] for x in b["lines"] + b["stale"] if x["basis"] == "human"}, r.text)

        full = {"part/1": admin.email, "finding/22": owner.email}
        assert (await deciders(owner))[0] == full, "리포트 주인은 제 리포트의 선을 그대로 본다(관리자가 그은 것도)"
        # 시스템 관리자는 이 보기를 열지 못한다(읽기 관문은 소유 · 같은 소속 · 보이는 세션 — 그대로다). 관리자 규칙은 identity 시험이 잰다
        seen, text = await deciders(reader, _aff_headers(reader.email))
        assert seen == {"part/1": mask_email(admin.email), "finding/22": mask_email(owner.email)}, seen
        assert owner.email not in text and admin.email not in text, "같은 소속 읽기 응답 어디에도 이메일이 없어야 한다"
    finally:
        await _drop(db, owner, reader, admin)


@ON_SESSION_LOOP
async def test_a_bridge_memo_shows_only_to_its_writer_and_a_system_admin(db, mirror, monkeypatch):
    """다리 메모(사용자 결정 「쓴 사람 · 관리자만」) — 사람 선의 메모(`note`)는 그 메모를 쓴 사람(`note_by`) · 시스템 관리자만 본다. 리포트
    주인이어도 남(관리자)이 쓴 메모는 못 보고, 같은 소속 읽기는 어느 메모도 못 본다 — 그 밖에는 칸이 빠지고 `note_hidden`. 확정 응답의
    `line` · 지우기 응답의 `was` 도 같은 규칙을 지난다. 이름 바뀐 짝을 다시 확정하며(relabel) 메모를 쓰면 쓴 사람이 바뀌고, 메모 없이
    맞추면 옛 메모와 쓴 사람이 남는다."""
    from app.config import settings
    from app.main import create_app
    from app.shared.auth import get_current_user
    from app.shared.identity import mask_email

    monkeypatch.setattr(settings, "heax_gateway_secret", SECRET)
    owner, rep = await _make(db, shared=AFF)
    reader, _ = await _make(db, with_report=False)
    admin, _ = await _make(db, admin=True, with_report=False)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        app = create_app()
        rid = rep.id
        url = f"/api/v1/reports/{rid}/cae/bridges"

        async def props_of(src: str, dst: str) -> dict:      # REST 가 다른 세션에서 쓴 것 — 정체 맵의 옛 값을 믿지 않는다
            return (await db.execute(select(OntoRelation).where(
                OntoRelation.report_id == rid, OntoRelation.src_key == f"{rid}/{src}", OntoRelation.dst_key == dst)
                .execution_options(populate_existing=True))).scalar_one().properties

        async def call(who, method, path, headers=None, **kw):
            app.dependency_overrides[get_current_user] = lambda: who
            async with _client(app) as c:
                r = await c.request(method, path, headers=headers or {}, **kw)
            assert r.status_code == 200, r.text
            return r.json()["data"], r.text

        got, _ = await call(admin, "POST", url, json={"src_key": "part/1", "dst_key": "cbt:metal-a", "note": "관리자 메모"})
        assert got["line"]["note"] == "관리자 메모" and got["line"]["note_by"] == admin.email, "쓴 사람은 제 메모를 본다"
        got, _ = await call(owner, "POST", url, json={"src_key": "finding/22", "dst_key": "cbt:fm-shock", "note": "주인 메모"})
        assert got["line"]["note"] == "주인 메모"
        assert (await props_of("part/1", "cbt:metal-a"))["note_by"] == admin.email
        assert (await props_of("finding/22", "cbt:fm-shock"))["note_by"] == owner.email

        async def memos(who, headers=None):
            data, text = await call(who, "GET", f"/api/v1/reports/{rep.id}/cae", headers=headers)
            b = data["bridges"]
            return ({x["src_key"]: (x.get("note"), x.get("note_hidden"), x.get("note_by"))
                     for x in b["lines"] + b["stale"] if x["basis"] == "human"}, text)

        seen, text = await memos(owner)
        assert seen == {"part/1": (None, True, admin.email), "finding/22": ("주인 메모", None, owner.email)}, seen
        assert "관리자 메모" not in text, "리포트 주인이어도 관리자가 쓴 메모는 못 본다"
        seen, text = await memos(reader, _aff_headers(reader.email))
        assert seen == {"part/1": (None, True, mask_email(admin.email)), "finding/22": (None, True, mask_email(owner.email))}, seen
        assert "관리자 메모" not in text and "주인 메모" not in text

        # 관리자는 이 보기를 열지 못한다(읽기 관문 그대로) — 확정 응답의 line 으로 본다. 이름이 그대로라 쓰지 않고 지금 선을 돌려준다
        got, _ = await call(admin, "POST", url, json={"src_key": "finding/22", "dst_key": "cbt:fm-shock"})
        assert got["already"] and got["line"]["note"] == "주인 메모", "시스템 관리자는 남의 메모를 본다"
        # 이름 바뀐 짝을 관리자가 메모 없이 다시 확정 — 이름 · 확정한 사람은 바뀌고 메모와 쓴 사람은 그대로
        pkg = _pkg()
        for o in pkg["objects"]:
            if o["type"] == "cae_finding" and o["key"] == "finding/22":
                o["label"] = o["properties"]["title"] = "바뀐 소견 제목"
        await svc.attach_ontology(db, rep, _raw(pkg))
        got, _ = await call(admin, "POST", url, json={"src_key": "finding/22", "dst_key": "cbt:fm-shock"})
        assert got["relabeled"]["now"] == "바뀐 소견 제목" and "noted" not in got
        kept = await props_of("finding/22", "cbt:fm-shock")
        assert (kept["decided_by"], kept["note"], kept["note_by"]) == (admin.email, "주인 메모", owner.email), kept
        seen, _ = await memos(owner)
        assert seen["finding/22"][0] == "주인 메모", "메모 없이 다시 확정해도 메모는 쓴 사람의 것이다"
        # 다시 바꾸고 관리자가 메모를 달아 확정 — 이제 그 메모는 관리자 것이다(주인에게 가린다)
        for o in pkg["objects"]:
            if o["type"] == "cae_finding" and o["key"] == "finding/22":
                o["label"] = o["properties"]["title"] = "또 바뀐 소견 제목"
        await svc.attach_ontology(db, rep, _raw(pkg))
        got, _ = await call(admin, "POST", url, json={"src_key": "finding/22", "dst_key": "cbt:fm-shock", "note": "관리자 새 메모"})
        assert got["relabeled"]["now"] == "또 바뀐 소견 제목" and got["line"]["note_by"] == admin.email and got["noted"]
        seen, text = await memos(owner)
        assert seen["finding/22"][:2] == (None, True) and "관리자 새 메모" not in text, seen
        # 지우기 응답의 was 도 — 주인이 관리자 메모가 달린 선을 지운다
        got, text = await call(owner, "DELETE", url, params={"src_key": "part/1", "dst_key": "cbt:metal-a"})
        assert "note" not in got["was"] and got["was"]["note_hidden"] is True and "관리자 메모" not in text, got["was"]
    finally:
        await _drop(db, owner, reader, admin)


@ON_SESSION_LOOP
async def test_a_key_shared_by_two_bridged_types_is_confirmed_on_the_type_the_call_names(db, mirror):
    """꾸러미 키는 타입 안에서만 유일하다 — 파트 `part/6` 과 소견 `part/6` 이 함께 있을 수 있다. 확정이 관계 · 코어 타입을 말하면 그 다리의
    해석 객체를 고른다. 예전엔 다리가 있는 타입 가운데 먼저 읽힌 것을 골라 소견 쪽은 확정할 길이 없었다(422 wrong_relation — 다음 판 목록
    11-15 「타입이 달라도 key 가 같은 때」). 말하지 않으면 예전처럼 먼저 읽힌 것이다."""
    u, rep = await _make(db)
    try:
        pkg = _pkg()
        finding = next(o for o in pkg["objects"] if o["type"] == "cae_finding" and o["key"] == "finding/5")
        finding["key"] = "part/6"
        for r in pkg["relations"]:
            for end in (r["src"], r["dst"]):
                if end == ["cae_finding", "finding/5"]:
                    end[1] = "part/6"
        await svc.attach_ontology(db, rep, _raw(pkg))
        got = await br.confirm(db, rep, src_key="part/6", relation="indicates", dst_key="cbt:fm-motor", by="owner@x")
        assert got["ok"] and got["line"]["src_type"] == "cae_finding", got
        got = await br.confirm(db, rep, src_key="part/6", dst_type="part", dst_key="cbt:wall", by="owner@x")
        assert got["ok"] and got["line"]["src_type"] == "cae_part", got
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_the_removed_lines_was_carries_its_core_end_like_the_lines_of_the_view(db, mirror):
    """지우기 응답의 `was` 는 보기의 선과 같은 꼴이다 — 코어 끝의 이름 · 살아 있나 · 그만 씀 · 처지(`dst_label` · `dst_active` ·
    `dst_deprecated` · `dst_state`)까지. 예전엔 그 넷을 빼고 돌려줘 무엇을 지웠는지(끝의 이름 · 처지)를 응답만으로는 몰랐다(다음 판 목록
    11-15). 살아 있는 끝 · 그만 쓴 끝 · 허브에서 지워진 끝."""
    from sqlalchemy import update
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        for dst, want in (("cbt:metal-a", ("Front\\Metal", True, False, None)),
                          ("cbt:part23", ("Part 23", True, True, None)),
                          ("cbt:pcb", ("PCB\\PCB", False, False, "gone"))):
            assert (await br.confirm(db, rep, src_key="part/1", dst_key=dst, by="owner@x"))["ok"]
            if want[3] == "gone":                 # 확정한 뒤 허브가 그 끝을 지웠다(층 1 이 남기는 꼴)
                await db.execute(update(OntoObject).where(OntoObject.type_slug == "part", OntoObject.key == dst,
                                                          OntoObject.report_id.is_(None)).values(deleted=True))
            got = await br.remove(db, rep, src_key="part/1", dst_key=dst)
            assert got["ok"], got
            w = got["was"]
            assert (w["dst_label"], w["dst_active"], w["dst_deprecated"], w["dst_state"]) == want, (dst, w)
            await db.commit()
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_reconfirming_an_unchanged_pair_with_a_new_memo_records_the_memo_and_its_writer(db, mirror):
    """부르는 글이 그대로인 짝을 새 메모와 함께 다시 확정하면 메모와 쓴 사람(`note_by`)만 새로 적는다(`noted`) — 확정한 사람 · 때 · 남긴
    이름은 그대로다. 예전에는 `already` 로 돌아가며 메모를 말없이 버렸다. 메모가 없거나 같은 사람의 같은 메모면 아무것도 쓰지 않는다."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())

        async def props() -> dict:
            return dict((await db.execute(select(OntoRelation).where(
                OntoRelation.report_id == rep.id, OntoRelation.src_key == f"{rep.id}/part/1",
                OntoRelation.dst_key == "cbt:metal-a").execution_options(populate_existing=True))).scalar_one().properties)

        assert (await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="a@x", note="첫 메모"))["ok"]
        await db.commit()
        first = await props()
        got = await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="b@x", note="새 메모")
        await db.commit()
        assert got["already"] and got["noted"] and "relabeled" not in got, got
        assert (got["line"]["note"], got["line"]["note_by"], got["line"]["decided_by"]) == ("새 메모", "b@x", "a@x"), got["line"]
        now = await props()
        assert now == {**first, "note": "새 메모", "note_by": "b@x"}, (first, now)
        for again in ({"by": "b@x", "note": "새 메모"}, {"by": "c@x", "note": ""}):
            got = await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", **again)
            assert got["already"] and "noted" not in got, (again, got)
        await db.commit()
        assert await props() == now, "같은 메모 · 메모 없는 다시 확정은 아무것도 바꾸지 않는다"
        # 같은 글을 다른 사람이 다시 적으면 그 사람의 메모다
        got = await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="c@x", note="새 메모")
        await db.commit()
        assert got["noted"] and (await props())["note_by"] == "c@x"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_old_bridge_memo_without_its_writer_is_shown_only_to_a_system_admin(db, mirror):
    """옛 선 — 메모는 있는데 쓴 사람(`note_by`)이 안 적혔다(이 칸을 두기 전에 확정한 것). 누가 썼는지 몰라 리포트 주인 · 확정한 사람에게도
    가리고 시스템 관리자만 본다."""
    from app.modules.reports.routes import _shown_bridge_lines

    owner, rep = await _make(db)
    admin, _ = await _make(db, admin=True, with_report=False)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert (await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by=owner.email, note="옛 메모"))["ok"]
        await db.commit()
        line = (await _lines(db, rep.id))[("part/1", "cbt:metal-a")]
        line.properties = {k: v for k, v in line.properties.items() if k != "note_by"}
        await db.commit()
        view = (await svc.ontology_view(db, rep))["bridges"]
        shown = {}
        for who in (owner, admin):
            lines = [dict(x) for x in view["lines"] if x["basis"] == "human"]
            await _shown_bridge_lines(db, who, rep, lines)
            shown[who.id] = (lines[0].get("note"), lines[0].get("note_hidden"))
        assert shown == {owner.id: (None, True), admin.id: ("옛 메모", None)}, shown
    finally:
        await _drop(db, owner, admin)


@ON_SESSION_LOOP
async def test_rest_refusals_carry_their_status_and_reason(db, mirror):
    from app.main import create_app
    from app.shared.auth import get_current_user

    owner, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: owner
        url = f"/api/v1/reports/{rep.id}/cae/bridges"
        async with _client(app) as c:
            async def post(**body):
                r = await c.post(url, json=body)
                return r.status_code, r.json().get("message") or ""
            st, why = await post(src_key="part/5", dst_key="cbt:fm-shock")
            assert st == 422 and why.startswith("wrong_type") and "part 에만" in why
            assert (await post(src_key="part/5", dst_key="cbt:pcb", dst_type="analysis_method"))[0] == 422
            assert (await post(src_key="contact/172", dst_key="cbt:pcb"))[1].startswith("no_bridge")
            assert (await post(src_key="part/999", dst_key="cbt:pcb"))[0] == 404
            assert (await post(src_key="campaign", dst_key="cbt:am-drop", relation="follows_method"))[0] == 200
            assert (await post(src_key="part/1", dst_key="cbt:metal-a"))[0] == 200
            st, why = await post(src_key="part/1", dst_key="cbt:metal-b")
            assert st == 409 and why.startswith("already_bound")
            r = await c.delete(url, params={"src_key": "part/3", "dst_key": "cbt:pcb"})
            assert r.status_code == 409 and r.json()["message"].startswith("rule_line")
            assert (await c.delete(url, params={"src_key": "part/3", "dst_key": "cbt:zzz"})).status_code == 404
            # 꾸러미를 안 실은 리포트에는 확정할 것이 없다
            bare = ImpactReport(id=ulid.new().str, session_id=rep.session_id, user_id=owner.id, kind="sphere", n_cases=0)
            db.add(bare)
            await db.commit()
            r = await c.post(f"/api/v1/reports/{bare.id}/cae/bridges", json={"src_key": "part/1", "dst_key": "cbt:pcb"})
            assert r.status_code == 409 and "꾸러미부터" in r.json()["message"]
    finally:
        await _drop(db, owner)


# ── 다리가 깨져도 붙이는 길은 선다(검토 11-11 P1 · P2) — 다시 짓기가 부르는 쪽 세션을 되감지 않는다 ─────────────────

SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")


def _bundle_for(html: bytes) -> bytes:
    """sphere 샘플 HTML + 그 각도 키로 고친 v14 꾸러미를 한 묶음(zip)으로 — 번들 반입이 같은 이름 줄기의 꾸러미를 싣는다."""
    import hashlib
    import io
    import zipfile

    from app.reports import parser
    keys = [c["case_key"] for c in parser.parse_html(html.decode("utf-8", "replace"), kind_hint="sphere")["cases"]]
    pkg = _pkg()
    pkg["source"]["html"] = {"file": "report.html", "sha256": hashlib.sha256(html).hexdigest()}
    runs = iter(keys)
    for o in pkg["objects"]:
        if o["type"] == "cae_run":
            o["properties"]["case_key"] = next(runs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("report.html", html)
        z.writestr("report.ontology.json", json.dumps(pkg))
    return buf.getvalue()


def _broken_plan(monkeypatch) -> None:
    async def boom(*a, **kw):
        raise RuntimeError("다리 계획이 깨졌다(시험)")
    monkeypatch.setattr(br, "plan", boom)


@ON_SESSION_LOOP
@pytest.mark.skipif(not SPHERE.exists(), reason="sphere 샘플 없음")
@pytest.mark.parametrize("broken", [False, True])
async def test_bundle_intake_survives_a_bridge_failure(db, monkeypatch, broken):
    """번들 반입은 꾸러미를 붙인 뒤 리포트 칸을 읽어 응답을 짓는다 — 다리가 세션을 되감으면 그 칸이 만료돼 500 이었다(P1)."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, _ = await _make(db, with_report=False)
    try:
        if broken:
            _broken_plan(monkeypatch)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post("/api/v1/reports/intake",
                             files={"file": ("bundle.zip", _bundle_for(SPHERE.read_bytes()), "application/zip")})
        assert r.status_code == 201, (r.status_code, r.text[:600])
        onto = r.json()["data"]["ontology"]
        assert onto["ok"] is True and onto["loaded"]["cae_part"] == 23
        if broken:
            assert onto["bridges"] == {"error": "RuntimeError: 다리 계획이 깨졌다(시험)"}
        else:
            assert {"rule", "human", "stale", "candidates", "unmatched", "unnamed"} <= set(onto["bridges"])
        rid = r.json()["data"]["report_id"]
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert stored["counts"]["loaded"]["cae_part"] == 23, "꾸러미 행은 다리와 상관없이 굳었다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_rest_attach_survives_a_bridge_failure(db, monkeypatch):
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    try:
        _broken_plan(monkeypatch)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post(f"/api/v1/reports/{rep.id}/cae",
                             files={"file": ("report.ontology.json", FIX.read_bytes(), "application/json")})
        assert r.status_code == 200, r.text[:400]
        got = r.json()["data"]
        assert got["bridges"] == {"error": "RuntimeError: 다리 계획이 깨졌다(시험)"} and got["counts"]["loaded"]["cae_part"] == 23
        assert "코어 다리를 못 지었습니다" in r.json()["message"]
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_broken_bridge_definition_fails_only_the_bridges(db, mirror, monkeypatch):
    """다리 정의(dynaforge-core.json)를 못 읽어도 꾸러미는 실리고, 다시 붙일 때 사람 선은 사람 표시만으로 남는다."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert (await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="o"))["ok"]
        await db.commit()

        def unreadable():
            raise ValueError("정의 파일을 못 읽었다(시험)")
        monkeypatch.setattr(br, "bridges", unreadable)
        pkg = _pkg()
        pkg["_note"] = str(pkg.get("_note") or "") + " (정의가 깨진 뒤 다시 낸 판)"
        got = await svc.attach_ontology(db, rep, _raw(pkg))
        assert got["already"] is False and got["counts"]["loaded"]["cae_part"] == 23
        assert got["bridges"] == {"error": "ValueError: 정의 파일을 못 읽었다(시험)"}
        human = (await db.execute(select(OntoRelation).where(
            OntoRelation.report_id == rep.id, OntoRelation.src_key == f"{rep.id}/part/1"))).scalars().all()
        assert [(h.dst_key, h.properties["basis"]) for h in human] == [("cbt:metal-a", "human")], "사람 선은 남는다"
        rule = (await db.execute(select(OntoRelation).where(
            OntoRelation.report_id == rep.id, OntoRelation.properties["basis"].astext == "rule"))).scalars().all()
        assert rule == [], "규칙 선은 꾸러미 선과 함께 걷혔고 다리가 깨져 다시 서지 않았다"
    finally:
        await _drop(db, u)


# ── 오류는 짧은 꼴로(검토 2차 11-11 항목 7) ─────────────────────────────────────────────────────

def test_an_error_goes_out_as_class_and_one_line_without_sql_or_parameters():
    """응답 · 7-1 원장의 오류(`bridges.error` · 보기 · 꾸러미 실패 까닭)는 짧은 꼴(300자 안) — SQL 문 · 매개변수 · DETAIL(값) · 배경 링크를
    싣지 않는다(전문은 서버 로그). 예전에는 SQLAlchemy 오류 전문(약 1.6 KB)이 그대로 실렸다. 드라이버 오류는 코드와 뜻(드라이버 예외
    이름)만이다 — 드라이버가 한 줄에 적은 글(제약 이름 · 값)도 싣지 않는다(사용자 결정 D10 ⑤ — 아래 실제 DB 시험). 우리가 지은 글은
    「클래스: 한 줄」 그대로다."""
    from sqlalchemy.exc import IntegrityError, PendingRollbackError

    orig = Exception("<class 'asyncpg.exceptions.UniqueViolationError'>: duplicate key value violates unique constraint "
                     "\"uq_onto_relations_edge\"\nDETAIL:  Key (src_key)=(비밀-값) already exists.")
    exc = IntegrityError("INSERT INTO onto_relations (relation, src_key) VALUES ($1, $2)", ("maps_to", "비밀-값"), orig)
    assert "[SQL" in str(exc) and "비밀-값" in str(exc), "전문은 문장 · 값까지 든다"
    assert br.short_error(exc) == "IntegrityError: UniqueViolationError", "드라이버 글(제약 이름)은 긴 꼴에만"
    orig.sqlstate = "23505"
    assert br.short_error(exc) == "IntegrityError: UniqueViolationError (SQLSTATE 23505)"
    gone = FileNotFoundError(2, "No such file or directory", "/data/svc/kooremapper/비밀-경로/x.json")
    assert br.short_error(gone) == "FileNotFoundError: [Errno 2] No such file or directory", "경로는 긴 꼴에만"
    pending = PendingRollbackError("Can't reconnect until invalid transaction is rolled back.  Please rollback() fully "
                                   "before proceeding", code="8s2b")
    assert "Background on this error" in str(pending)
    assert br.short_error(pending) == ("PendingRollbackError: Can't reconnect until invalid transaction is rolled back.  "
                                       "Please rollback() fully before proceeding")
    assert br.short_error(RuntimeError("x" * 1000)) == ("RuntimeError: " + "x" * 1000)[:300]
    assert br.short_error(RuntimeError()) == "RuntimeError"


@ON_SESSION_LOOP
@pytest.mark.parametrize("sql, params, want", [
    ("select 'rr-비밀-글자'::int", {}, "DBAPIError: InvalidTextRepresentationError (SQLSTATE 22P02)"),      # 값이 오류 글에 든다(F-13)
    ("select (:v)::int", {"v": "rr-비밀-인자"}, "DBAPIError: DataError (SQLSTATE 22000)"),                  # asyncpg 가 인자를 적는다(6a)
    ("select 1/0", {}, "DBAPIError: DivisionByZeroError (SQLSTATE 22012)"),
])
async def test_a_real_driver_error_goes_out_as_code_and_meaning_only(db, sql, params, want):
    """실제 DB 오류 — 짧은 꼴은 드라이버 예외 이름과 SQLSTATE 뿐이다. 드라이버가 한 줄에 적은 값(`invalid input syntax for type integer:
    "…"` · asyncpg 의 `invalid input for query argument $1: '…'`)은 응답 · 원장에 나가지 않고 긴 꼴(서버 로그)에만 있다(사용자 결정
    D10 ⑤ — 예전엔 그 한 줄이 그대로 나갔다)."""
    from sqlalchemy import text as sq
    try:
        await db.execute(sq(sql), params)
    except Exception as exc:  # noqa: BLE001
        if "rr-" in sql + str(params):
            assert "rr-비밀" in str(exc), "긴 꼴에는 값이 든다(이 시험의 전제)"
        got = br.short_error(exc)
    else:
        raise AssertionError("오류가 나야 한다")
    finally:
        await db.rollback()
    assert got == want, got
    assert "rr-비밀" not in got and "invalid input" not in got and "division by zero" not in got, got


@ON_SESSION_LOOP
@pytest.mark.parametrize("where", ["build", "view"])
async def test_a_bridge_failure_shaped_like_a_db_error_goes_out_short(db, monkeypatch, where):
    """다리 짓기(붙이기 응답)와 다리 보기(보기 응답)가 깨질 때 `bridges.error` 로 나가는 글도 짧은 꼴이다 — 실제 DB 오류 꼴(문장 · 매개변수 ·
    DETAIL 의 값이 든 여러 줄)을 넣어 잰다. 한 줄짜리 오류는 전문과 짧은 꼴이 같아서, 두 자리에 전문을 되돌려도 시험이 모두
    초록이었다(검토 3차 11-14 c2 · c3)."""
    from sqlalchemy.exc import IntegrityError

    orig = Exception("<class 'asyncpg.exceptions.UniqueViolationError'>: duplicate key value violates unique constraint "
                     "\"uq_onto_relations_edge\"\nDETAIL:  Key (src_key)=(비밀-값) already exists.")
    exc = IntegrityError("INSERT INTO onto_relations (relation, src_key) VALUES ($1, $2)", ("maps_to", "비밀-값"), orig)

    async def broken(*a, **kw):
        raise exc
    u, rep = await _make(db)
    try:
        if where == "build":
            monkeypatch.setattr(br, "plan", broken)
            got = await svc.attach_ontology(db, rep, FIX.read_bytes())
            assert got["counts"]["loaded"]["cae_part"] == 23
        else:
            await svc.attach_ontology(db, rep, FIX.read_bytes())
            monkeypatch.setattr(br, "view", broken)
            got = await svc.ontology_view(db, rep)
            assert got["loaded"] and len(got["parts"]) == 23
        err = got["bridges"]["error"]
        assert err == br.short_error(exc), "전문이 그대로 나갔다"
        assert not [s for s in ("INSERT", "[SQL", "[parameters", "DETAIL", "비밀-값", "\n") if s in err], err
    finally:
        await _drop(db, u)


# ── 꾸러미 붙이기는 리포트 행 잠금 아래 한 트랜잭션(검토 2차 11-11 항목 2 · 3 · 4) ─────────────────────────────

def _dup_edge(monkeypatch) -> None:
    """검사를 지난 결과에 선 하나를 두 번 끼워 넣는다 — 본 쓰기가 DB 유일 제약에서 깨진다(다리 밖의 실패를 만드는 손). 꾸러미에 든
    같은 관계는 검사가 422(duplicate_relation)로 거절하므로 이 손은 「검사 뒤 DB 실패」 만 만든다."""
    orig = op.check

    def dup(*a, **k):
        got = orig(*a, **k)
        got["edges"] = got["edges"] + got["edges"][:1]
        return got
    monkeypatch.setattr(op, "check", dup)


async def _package_files(db, sid: str, rid: str) -> list[str]:
    return sorted((await db.execute(select(SessionFile.filename).where(
        SessionFile.session_id == sid, SessionFile.filename.like(f"ontology/{rid}/%")))).scalars().all())


def _disk_files(uid: int, sid: str, rid: str) -> list[str]:
    d = storage.session_abs_dir(uid, sid) / "ontology" / rid
    return sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file()) if d.exists() else []


def _empty_dirs(uid: int, sid: str, rid: str) -> list[str]:
    """꾸러미 자리(`ontology/<리포트 id>/`) 아래의 빈 폴더 — 실패한 붙이기가 지문별 폴더를 남기지 않는지 본다."""
    d = storage.session_abs_dir(uid, sid) / "ontology" / rid
    return sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_dir() and not any(p.iterdir())) if d.exists() else []


def _variant(tag: str) -> bytes:
    pkg = _pkg()
    pkg["_note"] = str(pkg.get("_note") or "") + f" ({tag})"
    return _raw(pkg)


async def _count(db, model, *where) -> int:
    from sqlalchemy import func
    return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


def _columns_expired(obj) -> set[str]:
    """만료된 칸(관계 말고 열) — 비어 있어야 부르는 쪽이 async 에서 그 객체를 계속 읽는다."""
    from sqlalchemy import inspect
    return inspect(obj).expired_attributes & {c.key for c in inspect(type(obj)).column_attrs}


@ON_SESSION_LOOP
async def test_a_package_write_that_fails_rolls_back_and_leaves_no_file(db, monkeypatch):
    """본 쓰기가 DB 에서 깨지면(꾸러미 선 둘 → 유일 제약) 되감고 이번 파일 행 · 디스크 파일을 걷는다 — 옛 꾸러미 · 행 · 요약이 그대로이고
    리포트 객체 · 세션을 계속 쓸 수 있다. REST 는 500 과 짧은 까닭. 예전에는 깨진 커밋 뒤 만료된 객체를 읽다 PendingRollbackError 가 나
    정리가 돌지 않았고 파일 행 · 디스크 파일이 남았다."""
    import httpx
    from httpx import ASGITransport
    from sqlalchemy import text

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        files, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)
        rows = await _count(db, OntoObject, OntoObject.report_id == rid)
        assert files == [first["file"]] and len(disk) == 1
        _dup_edge(monkeypatch)
        raw = _variant("선이 겹친 판")
        with pytest.raises(svc.OntoAttachError) as err:
            await svc.attach_ontology(db, rep, raw)
        why = str(err.value)
        assert "UniqueViolationError" in why and "[SQL" not in why and "INSERT" not in why and len(why) <= 300, why
        assert not _columns_expired(rep), "되감은 뒤 리포트 객체를 다시 읽어 둔다"
        assert rep.ontology["sha256"] == first["sha256"]
        assert (await db.execute(text("select 1"))).scalar_one() == 1
        assert await _package_files(db, sid, rid) == files, "이번 파일 행이 남았다"
        assert _disk_files(uid, sid, rid) == disk, "이번 디스크 파일이 남았다"
        assert _empty_dirs(uid, sid, rid) == [], "실패한 붙이기의 지문 폴더가 빈 채로 남았다(다음 판 목록 11-15 「빈 폴더」)"
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert (stored["sha256"], stored["file_id"]) == (first["sha256"], first["file_id"])
        assert await _count(db, OntoObject, OntoObject.report_id == rid) == rows

        await db.refresh(u)                   # 되감기는 이 세션의 사용자 객체도 만료시켰다 — 라우트가 읽는다
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post(f"/api/v1/reports/{rid}/cae", files={"file": ("report.ontology.json", raw, "application/json")})
        assert r.status_code == 500 and r.json()["message"].startswith("온톨로지 꾸러미를 싣지 못했습니다"), r.text[:400]
        assert "UniqueViolationError" in r.json()["message"] and "[SQL" not in r.text
        assert await _package_files(db, sid, rid) == files and _disk_files(uid, sid, rid) == disk
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.skipif(not SPHERE.exists(), reason="sphere 샘플 없음")
async def test_bundle_intake_answers_with_an_ontology_error_when_the_package_write_fails(db, monkeypatch):
    """번들 반입의 리포트 · 세션은 꾸러미보다 먼저 굳는다 — 꾸러미 쓰기가 깨져도 500 이 아니라 반입 결과(201)에 `ontology` 오류를 싣는다.
    예전에는 500 이라 클라이언트가 다시 보내 리포트 · 세션이 둘씩 남았다."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, _ = await _make(db, with_report=False)
    uid = u.id
    try:
        _dup_edge(monkeypatch)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post("/api/v1/reports/intake",
                             files={"file": ("bundle.zip", _bundle_for(SPHERE.read_bytes()), "application/zip")})
        assert r.status_code == 201, (r.status_code, r.text[:600])
        data = r.json()["data"]
        onto = data["ontology"]
        assert onto["ok"] is False and "UniqueViolationError" in onto["error"], onto
        assert "[SQL" not in onto["error"] and len(onto["error"]) <= 300 and "다시 보내지 말고" in onto["why"], onto
        assert data["kind"] == "sphere" and data["n_cases"] > 0, "응답은 굳은 반입 그대로다"
        assert await _count(db, ImpactReport, ImpactReport.user_id == uid) == 1
        assert await _count(db, Session, Session.user_id == uid) == 1
        rid = data["report_id"]
        # 까닭이 무엇이든 맞는 글 — 「싣지 못했다」 고 단정하지 않고(굳히다 깨지면 실렸을 수 있다) 실렸는지 볼 자리를 말한다. 줄기 「싣지 못했」 로
        # 본다 — 끝맺음(「-다」 · 「-습니다」)에 기대면 말투를 바꾼 뒤 늘 참이 된다(콘솔 검토 T2 · 12-12)
        assert "싣지 못했" not in onto["why"] and f"GET /reports/{rid}/cae" in onto["why"], onto["why"]
        assert (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one() is None
        assert await _package_files(db, data["session_id"], rid) == [] and _disk_files(uid, data["session_id"], rid) == []
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("path", ["attach", "confirm", "remove"])
async def test_a_write_queued_behind_a_report_delete_is_a_404_and_writes_nothing(db, mirror, monkeypatch, path):
    """리포트 지우기가 커밋 전에 행을 쥔 동안 들어온 쓰기(꾸러미 붙이기 · 사람 선 확정 · 지우기) — 지우기가 굳으면 잠글 행이 없어 404 다.
    예전에는 잠금이 조용히 지나가 쓰기가 FK 에서 깨지고(500) 붙이기는 꾸러미 파일을 남겼다."""
    import asyncio

    import httpx
    from httpx import ASGITransport

    from app.database import SessionLocal
    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        if path == "remove":
            assert (await br.confirm(db, rep, src_key="part/1", dst_key="cbt:metal-a", by="o"))["ok"]
            await db.commit()
        before = await _package_files(db, sid, rid)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        url = f"/api/v1/reports/{rid}"
        async with SessionLocal() as sx, httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                                                            base_url="http://t") as c:
            rx = await sx.get(ImpactReport, rid)
            gate, real_commit = asyncio.Event(), sx.commit

            async def held_commit():                  # 지우기의 문장은 다 나갔고(행을 쥐었다) 커밋 앞에서 기다린다
                await sx.flush()
                await gate.wait()
                await real_commit()
            monkeypatch.setattr(sx, "commit", held_commit)
            td = asyncio.create_task(svc.delete_report(sx, rx))
            await asyncio.sleep(0.5)
            if path == "attach":
                call = c.post(f"{url}/cae", files={"file": ("report.ontology.json", _variant("지우는 중"), "application/json")})
            elif path == "confirm":
                call = c.post(f"{url}/cae/bridges", json={"src_key": "part/2", "dst_key": "cbt:wall"})
            else:
                call = c.delete(f"{url}/cae/bridges", params={"src_key": "part/1", "dst_key": "cbt:metal-a"})
            tw = asyncio.create_task(call)
            await asyncio.sleep(1.0)
            assert not tw.done(), "쓰기가 지우기의 행 잠금을 기다리지 않았다"
            gate.set()
            await asyncio.wait_for(td, 30)
            r = await asyncio.wait_for(tw, 30)
        assert r.status_code == 404 and "지워졌습니다" in r.json()["message"], (r.status_code, r.text[:400])
        assert await _count(db, ImpactReport, ImpactReport.id == rid) == 0
        assert before and await _package_files(db, sid, rid) == [] and _disk_files(uid, sid, rid) == [], \
            "지운 리포트의 꾸러미 파일(행 · 디스크)이 남았다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_already_is_decided_on_the_summary_read_after_the_lock(db):
    """「이미 실었다」 는 잠근 뒤 다시 읽은 요약으로 정한다 — B 가 리포트를 읽은 뒤 A 가 다른 꾸러미 Z 를 붙였으면, B 가 붙이는 X 는
    (B 가 본 옛 요약과 같아도) 정말로 싣는다. 거꾸로 지금 X 가 실려 있으면 already 로 **지금** 요약(파일)을 돌려준다. 예전에는 B 가
    잠그기 전에 읽은 요약으로 already 와 옛 X 요약을 냈고 DB 에는 Z 가 남았다."""
    from app.database import SessionLocal

    u, rep = await _make(db)
    rid, sid = rep.id, rep.session_id
    try:
        x = await svc.attach_ontology(db, rep, FIX.read_bytes())
        z_raw = _variant("Z")
        async with SessionLocal() as sb:
            rb = await sb.get(ImpactReport, rid)                          # B 가 읽었다(요약 X)
            await svc.attach_ontology(db, rep, z_raw)                     # 그사이 A 가 Z 를 붙였다
            got = await svc.attach_ontology(sb, rb, FIX.read_bytes())     # B 가 X 를 붙인다
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert got["already"] is False and got["sha256"] == x["sha256"] == stored["sha256"], (got["already"], stored["sha256"])
        assert stored["file_id"] == got["file_id"] != x["file_id"]
        assert await _package_files(db, sid, rid) == [got["file"]], "Z 의 파일은 지난 꾸러미로 지워졌다"

        async with SessionLocal() as sc:
            rc = await sc.get(ImpactReport, rid)                          # C 가 읽었다(요약 X — 그때 파일)
            await svc.attach_ontology(db, rep, z_raw)                     # Z 를 붙였다가
            now = await svc.attach_ontology(db, rep, FIX.read_bytes())    # 다시 X — 새 파일
            same = await svc.attach_ontology(sc, rc, FIX.read_bytes())
        assert same["already"] is True and same["file_id"] == now["file_id"] != got["file_id"], (same["file_id"], now["file_id"])
    finally:
        await _drop(db, u)


async def _stored_file(db, summary: dict) -> Path:
    """요약이 가리키는 꾸러미 파일의 디스크 자리 — 파일 행(`file_id`)의 rel_path 로 찾는다(내려받기가 읽는 길)."""
    row = await db.get(SessionFile, summary["file_id"], populate_existing=True)
    assert row is not None and row.filename == summary["file"], "요약의 file_id 가 가리키는 파일 행이 없다"
    return storage.abs_path(row.rel_path)


@ON_SESSION_LOOP
async def test_a_reattach_over_a_stale_file_row_keeps_the_new_file(db):
    """지난 꾸러미의 파일 행이 디스크 파일 없이 보여도(겹친 붙이기의 정리가 파일만 지우고 행은 아직인 틈 · 정리가 중간에 깨진 뒤) 그 빈 자리에
    다시 쓴 새 파일을 지우지 않는다. 예전에는 굳힌 뒤 정리가 옛 행의 경로를 지웠는데 그 경로가 방금 쓴 파일이었다 — 부르는 쪽은 ok 를 받고
    요약 · 파일 행은 있는데 디스크에 파일이 없었다(검토 3차 11-14). 옛 행은 새 행과 함께 사라진다."""
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        raw = FIX.read_bytes()
        a = await svc.attach_ontology(db, rep, raw)
        b = await svc.attach_ontology(db, rep, _variant("B"))
        assert _disk_files(uid, sid, rid) == [b["file"].removeprefix(f"ontology/{rid}/")], "A 의 옛 파일은 지워졌다"
        s = await db.get(Session, sid)                # 겹친 붙이기가 남기는 꼴 — A 의 옛 파일 행은 보이는데 디스크 파일은 이미 없다
        db.add(SessionFile(session_id=sid, filename=a["file"], rel_path=f"{s.storage_path}/{a['file']}", kind="generated",
                           size_bytes=len(raw), sha256=a["sha256"]))
        await db.commit()
        again = await svc.attach_ontology(db, rep, raw)
        assert again["already"] is False and again["sha256"] == a["sha256"]
        assert await _package_files(db, sid, rid) == [again["file"]], "옛 파일 행이 남았다"
        on_disk = await _stored_file(db, again)
        assert on_disk.is_file() and hashlib.sha256(on_disk.read_bytes()).hexdigest() == a["sha256"], \
            "방금 실은 꾸러미 파일이 디스크에 없다"
        assert _disk_files(uid, sid, rid) == [again["file"].removeprefix(f"ontology/{rid}/")], "B 의 옛 파일이 디스크에 남았다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_overlapping_attaches_keep_the_file_of_the_package_that_ends_up_stored(db, monkeypatch):
    """A 가 실려 있고 B 를 붙이는 동안 A 를 다시 보내도(B 의 잠금 뒤에 줄을 선다) 끝에 실린 꾸러미의 파일이 디스크에 있고 파일 행은 그것
    하나다. 예전에는 B 가 굳힌 뒤(잠금이 풀린 뒤) 옛 파일 A 를 디스크에서 먼저 지우고 행을 나중에 지웠다 — 그 틈에 잠금을 받은 A 가 아직 보이는
    옛 행을 「지난 꾸러미」 로 읽고 빈 자리에 다시 쓴 뒤 그 옛 행의 경로(방금 쓴 파일)를 지웠다. 둘 다 ok 를 받았다(검토 3차 11-14).
    그 틈을 넓혀 잰다 — 앞 붙이기가 잠금을 푼 뒤에 또 커밋하면(옛 판의 정리) 뒤 붙이기가 끝날 때까지 미룬다. 고친 판에는 그런 커밋이 없다."""
    import asyncio

    from app.database import SessionLocal

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        a_raw, b_raw = FIX.read_bytes(), _variant("B")
        await svc.attach_ontology(db, rep, a_raw)
        async with SessionLocal() as s1, SessionLocal() as s2:
            r1, r2 = await s1.get(ImpactReport, rid), await s2.get(ImpactReport, rid)
            gate, later, real_commit, commits = asyncio.Event(), asyncio.Event(), s1.commit, []

            async def held_commit():
                commits.append(1)
                if len(commits) == 1:                 # B 의 문장은 다 나갔고(리포트 행을 쥐었다) 커밋 앞에서 기다린다
                    await s1.flush()
                    await gate.wait()
                else:                                 # 잠금을 푼 뒤의 커밋 — 뒤 붙이기가 끝난 뒤에 보낸다
                    await later.wait()
                await real_commit()
            monkeypatch.setattr(s1, "commit", held_commit)
            tb = asyncio.create_task(svc.attach_ontology(s1, r1, b_raw))
            await asyncio.sleep(0.5)
            ta = asyncio.create_task(svc.attach_ontology(s2, r2, a_raw))
            await asyncio.sleep(0.5)
            assert not ta.done(), "뒤 붙이기가 앞 붙이기의 리포트 행 잠금을 기다리지 않았다"
            gate.set()
            got_a = await asyncio.wait_for(ta, 60)
            later.set()
            got_b = await asyncio.wait_for(tb, 60)
        assert got_b["already"] is False and got_a["already"] is False, (got_b["already"], got_a["already"])
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert stored["sha256"] == got_a["sha256"] == hashlib.sha256(a_raw).hexdigest() and stored["file_id"] == got_a["file_id"]
        assert await _package_files(db, sid, rid) == [got_a["file"]], "끝에 실린 꾸러미의 파일 행 하나만 남는다"
        on_disk = await _stored_file(db, got_a)
        assert on_disk.is_file() and hashlib.sha256(on_disk.read_bytes()).hexdigest() == stored["sha256"], \
            "끝에 실린 꾸러미의 파일이 디스크에 없다"
        assert _disk_files(uid, sid, rid) == [got_a["file"].removeprefix(f"ontology/{rid}/")], "옛 파일이 디스크에 남았다"
    finally:
        await _drop(db, u)


async def _waits_for_a_lock(pid: int) -> None:
    """DB 연결 `pid` 가 남이 쥔 잠금 앞에 설 때까지 기다린다(pg_locks 의 아직 못 받은 줄) — 잠을 재서 「이쯤이면 막혔다」 고 짐작하지 않는다."""
    import asyncio

    from sqlalchemy import text

    from app.database import SessionLocal
    async with SessionLocal() as probe:
        for _ in range(300):
            if (await probe.execute(text("select count(*) from pg_locks where pid = :pid and not granted"),
                                    {"pid": pid})).scalar_one():
                return
            await asyncio.sleep(0.05)
    raise AssertionError(f"DB 연결 {pid} 가 15초 안에 잠금 앞에 서지 않았다")


@ON_SESSION_LOOP
async def test_an_attach_queued_behind_a_session_delete_does_not_deadlock_with_it(db):
    """붙이기는 세션 행(KEY SHARE)을 리포트 행보다 먼저 쥔다 — 세션 지우기(세션 행 → 연쇄로 리포트 행)와 같은 차례다. 세션 지우기가 세션 행을
    쥔 동안 온 붙이기는 그 행 앞에서 아무것도 쥐지 않고 기다리고, 지우기가 굳으면 잠글 리포트 행이 없어 404 다. 세션 행을 먼저 쥐지 않으면
    붙이기가 리포트 행을 쥔 채 꾸러미 파일 행의 FK 검사에서 세션 행을 기다리고 지우기의 연쇄는 그 리포트 행을 기다려 교착한다 — 그 잠금 줄을
    빼도 시험이 모두 초록이었다(검토 3차 11-14 d6)."""
    import asyncio

    from sqlalchemy import text

    from app.database import SessionLocal

    u, rep = await _make(db)
    rid, sid = rep.id, rep.session_id
    try:
        async with SessionLocal() as sh, SessionLocal() as sa:
            ra = await sa.get(ImpactReport, rid)
            pid = (await sa.execute(text("select pg_backend_pid()"))).scalar_one()
            await sh.execute(select(Session.id).where(Session.id == sid).with_for_update())      # 세션 지우기가 먼저 쥐는 세션 행
            ta = asyncio.create_task(svc.attach_ontology(sa, ra, FIX.read_bytes()))
            try:
                await _waits_for_a_lock(pid)
                await sh.execute(delete(Session).where(Session.id == sid))                       # 연쇄로 리포트 행까지 지운다
                await sh.commit()
            finally:
                await sh.rollback()
                got = (await asyncio.gather(asyncio.wait_for(ta, 60), return_exceptions=True))[0]
        assert isinstance(got, br.ReportGone), got
    finally:
        await _drop(db, u)


# ── 다리 커밋이 깨지면 되감고 다시 읽는다(검토 2차 11-11 항목 6) ─────────────────────────────────────────

async def _kill_connection(dbx) -> None:
    """이 세션이 쥔 DB 연결을 서버 쪽에서 끊는다(pg_terminate_backend — 자기 연결만) — 커밋 중 연결이 끊긴 것을 만든다."""
    import asyncio

    import asyncpg
    from sqlalchemy import text

    from app.config import settings
    pid = (await dbx.execute(text("select pg_backend_pid()"))).scalar_one()
    c = await asyncpg.connect(settings.database_url.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        await c.fetchval("select pg_terminate_backend($1)", pid)
    finally:
        await c.close()
    await asyncio.sleep(0.2)


@ON_SESSION_LOOP
async def test_a_lost_commit_after_the_rebuild_rolls_back_and_rereads(db, monkeypatch):
    """같은 꾸러미 다시 붙이기의 다리 커밋에서 연결이 끊기면 — 되감고 리포트를 다시 읽어 두고 짧은 오류를 돌려준다. 그 뒤 세션 · 리포트
    객체를 그대로 쓸 수 있다. 예전에는 깨진 트랜잭션을 둔 채 돌아와 부르는 쪽의 다음 문장이 깨졌다(7-1 은 원장을 못 적었다)."""
    from sqlalchemy import text

    u, rep = await _make(db)
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        real_commit = db.commit

        async def lost_commit():
            monkeypatch.setattr(db, "commit", real_commit)
            await _kill_connection(db)
            await real_commit()
        monkeypatch.setattr(db, "commit", lost_commit)
        got = await svc.attach_ontology(db, rep, FIX.read_bytes())      # 같은 바이트 — 다리만 다시 짓고 커밋한다
        assert got["already"] is True and set(got["bridges"]) == {"error"}, got["bridges"]
        err = got["bridges"]["error"]
        assert "[SQL" not in err and "Background" not in err and len(err) <= 300, err
        assert not _columns_expired(rep) and rep.ontology["sha256"] == first["sha256"]
        assert (await db.execute(text("select 1"))).scalar_one() == 1
        await db.commit()
        assert "error" not in (await svc.attach_ontology(db, rep, FIX.read_bytes()))["bridges"], "다음 붙이기는 다시 짓는다"
    finally:
        await _drop(db, u)


# ── 굳히다 깨진 붙이기 — 굳었는지는 다시 읽어 정한다(검토 3차 11-14 결함 7) ─────────────────────────────────────

def _lose_the_commit_answer(monkeypatch, dbx) -> None:
    """다음 커밋 한 번을 굳힌 뒤에 깨뜨린다 — 서버는 굳혔는데 그 응답이 돌아오지 않은 것(그 사이 연결이 끊김)을 만든다."""
    real_commit = dbx.commit

    async def lost_answer():
        monkeypatch.setattr(dbx, "commit", real_commit)
        await real_commit()
        raise ConnectionError("굳힌 응답 유실(시험)")
    monkeypatch.setattr(dbx, "commit", lost_answer)


@ON_SESSION_LOOP
async def test_an_attach_whose_commit_landed_but_lost_its_answer_is_an_attach(db, monkeypatch):
    """굳히는 문장(COMMIT)이 굳고 응답만 잃으면 붙은 것이다 — 다시 읽은 요약이 이번 파일 행을 가리키므로 여느 붙이기처럼 답하고 옛 디스크
    파일을 걷는다. 예전에는 굳은 새 행이 가리키는 새 파일을 지우고 「아무것도 바꾸지 않았다」 로 답했다 — 같은 꾸러미를 다시 붙여도
    「이미 실었다」 라 파일이 돌아오지 않았다(검토 3차 11-14 결함 7)."""
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        raw = _variant("응답을 잃은 판")
        _lose_the_commit_answer(monkeypatch, db)
        got = await svc.attach_ontology(db, rep, raw)
        assert got["already"] is False and got["sha256"] == hashlib.sha256(raw).hexdigest() != first["sha256"]
        assert "error" not in got["bridges"], got["bridges"]
        assert not _columns_expired(rep) and rep.ontology["file_id"] == got["file_id"]
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert (stored["sha256"], stored["file_id"]) == (got["sha256"], got["file_id"]), "굳은 요약이 돌려준 것과 다르다"
        assert await _package_files(db, sid, rid) == [got["file"]], "파일 행은 새 것 하나다"
        path = await _stored_file(db, got)
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == got["sha256"], "굳은 꾸러미의 파일이 없다"
        assert _disk_files(uid, sid, rid) == [got["file"].removeprefix(f"ontology/{rid}/")], "옛 파일이 디스크에 남았다"
        again = await svc.attach_ontology(db, rep, raw)
        assert again["already"] is True and again["file_id"] == got["file_id"]
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("bound", ["waits", "gives_up"])
async def test_an_attach_rereads_only_after_a_commit_still_running_on_the_server_has_landed(db, monkeypatch, bound):
    """사용자 결정 12-03 8c — 굳히는 문장(COMMIT)이 서버에서 아직 도는데 연결이 먼저 끊기면(응답을 잃었다) 붙이기는 리포트 행을 짧은 한도로
    다시 잠근 뒤 읽는다. 그 굳히기가 리포트 행 잠금을 쥐고 있어 끝날 때까지 기다린다 — 굳으면 여느 붙이기로 답하고 파일이 남는다. 예전엔
    바로 읽어 굳기 전 요약을 보고 「굳지 않았다」 로 읽어 이번 파일을 지운 뒤 그 굳히기가 굳었다(굳은 요약이 없는 파일을 가리켰다). 한도를
    넘기면(gives_up — 한도를 시험에서 줄인다) 다시 읽지 못한 것이다 — 「실렸는지 모른다」 이고 파일을 지우지 않는다(굳은 요약이 가리킨다).

    서버에서 도는 굳히기는 그 리포트 행의 미뤄진 제약 트리거(pg_sleep)로 만든다 — 클라이언트 쪽 소켓을 닫아도 서버는 굳힌다."""
    import asyncio
    from sqlalchemy import text
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    fn, trg = f"koorm_test_slow_{uid}", f"koorm_test_slow_{uid}"
    if bound == "gives_up":
        monkeypatch.setattr(svc, "REREAD_LOCK_TIMEOUT", "300ms")
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        await db.execute(text(f"create function {fn}() returns trigger language plpgsql as $$ begin "     # 트랜잭션에 한 번만 2초
                              "if current_setting('koorm_test.slept', true) is distinct from '1' then "
                              "perform set_config('koorm_test.slept', '1', true); perform pg_sleep(2); end if; "
                              "return null; end $$"))
        await db.execute(text(f"create constraint trigger {trg} after update on impact_reports deferrable initially deferred "
                              f"for each row when (new.id = '{rid}') execute function {fn}()"))
        await db.commit()
        raw = _variant("서버에서 아직 굳히는 판")
        real_commit = db.commit

        async def commit_still_running():
            monkeypatch.setattr(db, "commit", real_commit)
            conn = (await (await db.connection()).get_raw_connection()).driver_connection
            job = asyncio.ensure_future(real_commit())
            await asyncio.sleep(0.5)            # 서버는 굳히는 중(트리거의 pg_sleep) — 리포트 행 잠금을 쥐고 있다
            conn.terminate()                    # 클라이언트 쪽만 끊는다 — 서버는 끝까지 굳힌다
            try:
                await job
            except BaseException:               # noqa: BLE001
                pass
            raise ConnectionError("굳히는 중 연결 끊김(시험)")
        monkeypatch.setattr(db, "commit", commit_still_running)
        if bound == "waits":
            got = await svc.attach_ontology(db, rep, raw)
            assert got["already"] is False and got["sha256"] == hashlib.sha256(raw).hexdigest() != first["sha256"], got
            from app.database import SessionLocal
            async with SessionLocal() as other:     # 다시 잠근 행을 쥔 채 돌아오지 않는다 — 다른 길이 바로 잠근다
                await other.execute(select(ImpactReport.id).where(ImpactReport.id == rid).with_for_update(nowait=True))
                await other.rollback()
            path = await _stored_file(db, got)
        else:
            with pytest.raises(svc.OntoAttachError) as err:
                await svc.attach_ontology(db, rep, raw)
            assert err.value.unknown is True, str(err.value)
            await db.rollback()
            await asyncio.sleep(2.5)            # 그 굳히기가 끝난다
            stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
            path = await _stored_file(db, stored)
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == hashlib.sha256(raw).hexdigest(), \
            "굳은 요약이 가리키는 파일이 없다"
    finally:
        await db.rollback()
        await db.execute(text(f"drop trigger if exists {trg} on impact_reports"))
        await db.execute(text(f"drop function if exists {fn}()"))
        await db.commit()
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_attach_whose_commit_died_before_landing_changes_nothing(db, monkeypatch):
    """굳히다 깨졌고 굳지 않았으면(연결이 COMMIT 앞에서 끊김) 다시 읽은 요약이 옛 것이다 — 이번 디스크 파일을 걷고 OntoAttachError
    (`unknown` 거짓). 옛 꾸러미 · 행 · 파일이 그대로다. 굳히다 깨진 것을 모두 굳었다고 읽으면 옛 요약을 새 붙이기의 답으로 돌려준다."""
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        files, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)
        rows = await _count(db, OntoObject, OntoObject.report_id == rid)
        real_commit = db.commit

        async def dead_commit():
            monkeypatch.setattr(db, "commit", real_commit)
            await _kill_connection(db)
            await real_commit()
        monkeypatch.setattr(db, "commit", dead_commit)
        with pytest.raises(svc.OntoAttachError) as err:
            await svc.attach_ontology(db, rep, _variant("굳지 않은 판"))
        assert err.value.unknown is False and "실렸는지 모릅니다" not in str(err.value), str(err.value)
        assert not _columns_expired(rep) and rep.ontology["sha256"] == first["sha256"]
        assert await _package_files(db, sid, rid) == files, "이번 파일 행이 남았다"
        assert _disk_files(uid, sid, rid) == disk, "이번 디스크 파일이 남았다"
        assert await _count(db, OntoObject, OntoObject.report_id == rid) == rows
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_cancelled_attach_leaves_no_file_and_no_folder(db, monkeypatch):
    """파일을 쓰고 굳히기 전에 끊긴 붙이기(재기동 — `CancelledError` 는 `except Exception` 을 지난다)는 이번에 쓴 파일과 그 지문 폴더를
    걷고 끊김을 그대로 올린다. 굳히는 문장을 보내기 전이라 이 파일은 이번 붙이기만 쓴 것이 분명하다. 예전엔 파일이 행 없이 남았다(다음 판
    목록 11-15). 트랜잭션은 부르는 쪽이 세션을 닫을 때 되감긴다 — 옛 꾸러미 · 행 · 파일이 그대로다."""
    import asyncio
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        files, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)

        async def cut(dbx, report):
            raise asyncio.CancelledError
        monkeypatch.setattr(br, "rebuild_quietly", cut)
        with pytest.raises(asyncio.CancelledError):
            await svc.attach_ontology(db, rep, _variant("끊긴 판"))
        await db.rollback()
        assert await _package_files(db, sid, rid) == files and _disk_files(uid, sid, rid) == disk, "끊긴 붙이기의 파일이 남았다"
        assert _empty_dirs(uid, sid, rid) == [], "끊긴 붙이기의 지문 폴더가 남았다"
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert stored["sha256"] == first["sha256"]
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_cleanup_that_cannot_remove_the_file_still_gives_the_original_reason(db, monkeypatch):
    """굳히지 못한 붙이기가 이번 파일을 지우다 깨져도(권한 · 입출력) 치우기의 오류가 원래 까닭을 가리지 않는다 — OntoAttachError 는 원래
    까닭(굳히다 끊긴 연결)이고 못 지운 파일은 경고 로그 한 줄이다. 예전엔 치우기의 OSError 가 새 원래 까닭이 사라졌다(다음 판 목록 11-15)."""
    real_unlink = Path.unlink
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        real_commit = db.commit

        async def dead_commit():
            monkeypatch.setattr(db, "commit", real_commit)
            await _kill_connection(db)
            await real_commit()

        def stuck(self, missing_ok=False):
            if f"ontology/{rid}/" in str(self):
                raise PermissionError(13, "Permission denied(시험)", str(self))
            return real_unlink(self, missing_ok=missing_ok)
        monkeypatch.setattr(db, "commit", dead_commit)
        monkeypatch.setattr(Path, "unlink", stuck)
        with pytest.raises(svc.OntoAttachError) as err:
            await svc.attach_ontology(db, rep, _variant("못 지우는 판"))
        assert "PermissionError" not in str(err.value) and err.value.unknown is False, str(err.value)
    finally:
        monkeypatch.setattr(Path, "unlink", real_unlink)
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_reattaching_leaves_at_most_the_last_emptied_folder(db):
    """다시 붙이면 옛 꾸러미 파일은 굳힌 뒤(잠금이 풀린 뒤)에 지워 그 지문 폴더가 빈다 — 그때는 걷지 못하고(뒤의 붙이기가 그 폴더에 쓰려는
    참일 수 있다) 다음 붙이기가 리포트 잠금 아래에서 걷는다. 그래서 빈 폴더는 붙일 때마다 쌓이지 않고 마지막에 비운 하나뿐이다."""
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        for tag in ("A", "B", "C", "D"):
            await svc.attach_ontology(db, rep, _variant(tag))
        assert len(_disk_files(uid, sid, rid)) == 1 and len(_empty_dirs(uid, sid, rid)) == 1, \
            (_disk_files(uid, sid, rid), _empty_dirs(uid, sid, rid))
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_attach_sweeps_rowless_package_files_older_than_an_hour_under_the_report_lock(db, monkeypatch):
    """사용자 결정 12-03 8b — 행 없는 꾸러미 파일(굳었는지 모르는 붙이기가 둔 것)은 다음 붙이기가 리포트 잠금 아래에서 1시간 넘은 것만
    쓴다. 갓 생긴 것은 잠금이 풀린 뒤 제 파일을 치우는 중인 붙이기의 것일 수 있어 둔다(RF-A-1). 행이 가리키는 파일은 나이와 상관없이
    둔다 — 쓴 뒤에 깨진 붙이기(옛 행 · 파일이 그대로 남는다)로 본다."""
    import os
    import time
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, _variant("A"))
        place = storage.session_abs_dir(uid, sid) / "ontology" / rid
        old = place / "aaaaaaaaaaaa" / "stray.ontology.json"
        fresh = place / "bbbbbbbbbbbb" / "stray.ontology.json"
        for f in (old, fresh):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"{}")
        hour_ago = time.time() - svc.ROWLESS_PACKAGE_MIN_AGE_S - 60
        os.utime(old, (hour_ago, hour_ago))
        kept = await _stored_file(db, first)
        os.utime(kept, (hour_ago, hour_ago))          # 행이 가리키는 파일은 늙어도 행 없는 파일이 아니다
        _dup_edge(monkeypatch)                        # 쓸기 뒤 DB 에서 깨진다 — 되감겨 옛 행 · 파일이 남는다
        with pytest.raises(svc.OntoAttachError):
            await svc.attach_ontology(db, rep, _variant("B"))
        files = _disk_files(uid, sid, rid)
        assert "aaaaaaaaaaaa/stray.ontology.json" not in files, files
        assert "bbbbbbbbbbbb/stray.ontology.json" in files, "갓 생긴 행 없는 파일을 지웠다"
        assert not (place / "aaaaaaaaaaaa").exists(), "비게 된 폴더가 남았다"
        assert kept.is_file() and await _package_files(db, sid, rid) == [first["file"]], "행이 가리키는 파일을 지웠다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("lost", ["disk_only", "row_and_disk"])
async def test_reattaching_the_same_package_brings_back_its_missing_file(db, lost):
    """같은 바이트를 다시 붙이면 행은 그대로 두는데(멱등) — 그 꾸러미의 파일이 디스크에 없거나(밖에서 지움) 파일 행째 사라졌으면(세션 파일
    지우기) 「이미 실었다」 로 끝내지 않고 다시 싣는다. 예전엔 `already` 라 파일이 돌아오지 않았다(다음 판 목록 11-15)."""
    from app.modules.sessions import services as sess_svc
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        path = await _stored_file(db, first)
        if lost == "disk_only":
            path.unlink()
        else:
            await sess_svc.delete_file(db, await db.get(SessionFile, first["file_id"]))
        again = await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert again["already"] is False and again["sha256"] == first["sha256"], again
        back = await _stored_file(db, again)
        assert back.is_file() and hashlib.sha256(back.read_bytes()).hexdigest() == first["sha256"]
        assert await _package_files(db, sid, rid) == [again["file"]]
        assert (await svc.attach_ontology(db, rep, FIX.read_bytes()))["already"] is True, "파일이 온전하면 예전처럼 멱등"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_attach_that_cannot_tell_whether_it_landed_says_so_and_keeps_the_file(db, monkeypatch):
    """굳히다 깨졌고 리포트를 다시 읽지도 못하면 실렸는지 모른다 — OntoAttachError(`unknown` 참)이고 이번 디스크 파일을 지우지 않는다
    (굳었으면 새 파일 행이 그 파일을 가리킨다). 옛 파일도 건드리지 않는다. REST 500 은 「아무것도 바꾸지 않았다」 대신 그 사실과 확인하는
    길을 말한다. 같은 꾸러미를 다시 붙이면 「이미 실었다」 이고 파일이 있다."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        disk = _disk_files(uid, sid, rid)
        raw = _variant("실렸는지 모르는 판")
        _lose_the_commit_answer(monkeypatch, db)

        async def unreadable(*a, **k):
            return False
        with monkeypatch.context() as m:
            m.setattr(br, "reread", unreadable)
            with pytest.raises(svc.OntoAttachError) as err:
                await svc.attach_ontology(db, rep, raw)
        why = str(err.value)
        assert err.value.unknown is True and why.startswith("실렸는지 모릅니다") and "ConnectionError" in why, why
        assert br.short_error(err.value).startswith("OntoAttachError: 실렸는지 모릅니다"), "원장 · 경고에 싣는 짧은 꼴의 앞에 온다"
        await db.rollback()
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert stored["sha256"] == hashlib.sha256(raw).hexdigest(), "이 시험의 손은 굳힌 뒤에 깨뜨린다"
        assert (await _stored_file(db, stored)).is_file(), "굳은 꾸러미의 파일을 지웠다"
        assert set(disk) < set(_disk_files(uid, sid, rid)), "옛 파일은 건드리지 않는다 — 굳었는지 모른다"
        again = await svc.attach_ontology(db, rep, raw)
        assert again["already"] is True and (await _stored_file(db, again)).is_file()

        async def unknown(*a, **k):
            raise svc.OntoAttachError("ConnectionError: 굳힌 응답 유실(시험)", unknown=True)
        monkeypatch.setattr(svc, "attach_ontology", unknown)
        await db.refresh(u)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post(f"/api/v1/reports/{rid}/cae", files={"file": ("report.ontology.json", raw, "application/json")})
        msg = r.json()["message"]
        assert r.status_code == 500 and "실렸는지 모릅니다" in msg and "아무것도 바꾸지 않았습니다" not in msg, r.text[:400]
        assert f"GET /reports/{rid}/cae" in msg and "ConnectionError" in msg
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_lost_commit_answer_keeps_the_file_a_later_attach_put_on_the_same_place(db, monkeypatch):
    """굳힌 응답을 잃은 붙이기(X)가 다시 읽기 전에 다른 붙이기 둘이 굳으면 — 다른 꾸러미(Y)가 X 의 파일을 옛 파일로 걷고, 그 뒤 같은
    X 가 비어 있는 그 자리를 다시 쓴다 — 다시 읽은 요약은 이번 파일 행을 가리키지 않는다. 답은 OntoAttachError(`unknown` 거짓)이되
    이번 디스크 파일을 지우면 안 된다(그 자리의 파일은 뒤의 붙이기가 굳힌 꾸러미의 것이다). 예전에는 지웠다 — 요약과 파일 행은 X 를
    가리키는데 파일이 없었고, 같은 꾸러미를 다시 붙여도 「이미 실었다」 라 돌아오지 않았다(재검토 11-15 RF-A-1)."""
    from app.database import SessionLocal

    u, rep = await _make(db)
    rid, sid = rep.id, rep.session_id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        x_raw, y_raw = _variant("응답을 잃은 X"), _variant("그 틈에 굳은 Y")
        x_sha = hashlib.sha256(x_raw).hexdigest()
        later: dict = {}
        real_reread = svc._settled_reread       # 굳히는 문장을 보낸 뒤의 다시 읽기 — 리포트 행을 다시 잠근 뒤 읽는다(12-03 8c)

        async def others_first(dbx, report, rid_):
            monkeypatch.setattr(svc, "_settled_reread", real_reread)
            for raw in (y_raw, x_raw):          # 되감은 뒤 · 다시 잠그기 전 — 리포트 잠금은 풀려 있다
                async with SessionLocal() as s:
                    later.update(await svc.attach_ontology(s, await s.get(ImpactReport, rid), raw))
            return await real_reread(dbx, report, rid_)
        monkeypatch.setattr(svc, "_settled_reread", others_first)
        _lose_the_commit_answer(monkeypatch, db)
        with pytest.raises(svc.OntoAttachError) as err:
            await svc.attach_ontology(db, rep, x_raw)
        assert err.value.unknown is False and "실렸는지 모릅니다" not in str(err.value), str(err.value)
        assert later["already"] is False and later["file"] == f"ontology/{rid}/{x_sha[:12]}/report.ontology.json", \
            "이 시험의 손은 뒤의 X 가 같은 자리를 다시 쓰게 한다"
        await db.rollback()
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert (stored["sha256"], stored["file_id"]) == (x_sha, later["file_id"]), "실린 것은 뒤의 붙이기가 굳힌 X 다"
        assert await _package_files(db, sid, rid) == [later["file"]], "파일 행은 뒤의 붙이기 것 하나다"
        path = await _stored_file(db, stored)
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == x_sha, "뒤의 붙이기가 굳힌 꾸러미의 파일을 지웠다"
        await db.refresh(rep)                   # 위에서 되감으며 만료됐다 — 다시 읽고 같은 꾸러미를 다시 붙인다
        again = await svc.attach_ontology(db, rep, x_raw)
        assert again["already"] is True and (await _stored_file(db, again)).is_file()
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_attach_whose_write_failed_leaves_the_place_to_a_later_attach(db, monkeypatch):
    """디스크 쓰기가 깨진 붙이기(X) — 되감은 뒤 · 다시 읽기 전에 다른 붙이기가 같은 X 를 그 자리에 굳히면 그 자리의 파일은 뒤의 붙이기
    것이다. 깨진 붙이기는 더 지우지 않는다. 예전에는 「이번 디스크 파일」 이라며 그 자리를 지웠다 — 요약과 파일 행은 X 를 가리키는데 파일이
    없었다(재검토 11-15 RF-A-1 을 고치며 찾은 같은 갈래). 자리는 이제 O_EXCL 로 만들어 잡으므로(고침 커밋 적대 검토 12-04 RVX5) 깨진
    붙이기는 제가 만든 빈 파일을 되감기 전에(잠금을 쥔 채) 지우고, 뒤의 붙이기가 그 자리를 다시 잡는다."""
    from app.database import SessionLocal

    u, rep = await _make(db)
    rid, sid = rep.id, rep.session_id
    try:
        x_raw = _variant("쓰기가 깨진 X")
        x_sha = hashlib.sha256(x_raw).hexdigest()
        later: dict = {}
        failed: list = []
        real_reread, real_write = br.reread, svc.storage.write_reserved

        def no_room(box, data):                 # 첫 쓰기만 — 잡은 자리에 쓰기 전에 깨진다(fd 는 정리가 닫는다)
            if failed:
                return real_write(box, data)
            failed.append(data)
            raise OSError(28, "No space left on device(시험)")

        async def another_first(dbx, report, rid_):
            monkeypatch.setattr(br, "reread", real_reread)
            async with SessionLocal() as s:     # 되감은 뒤 · 다시 읽기 전 — 리포트 잠금은 풀려 있다
                later.update(await svc.attach_ontology(s, await s.get(ImpactReport, rid), x_raw))
            return await real_reread(dbx, report, rid_)
        monkeypatch.setattr(svc.storage, "write_reserved", no_room)
        monkeypatch.setattr(br, "reread", another_first)
        with pytest.raises(svc.OntoAttachError) as err:
            await svc.attach_ontology(db, rep, x_raw)
        assert err.value.unknown is False and "OSError" in str(err.value), str(err.value)
        assert later["already"] is False and later["file"] == f"ontology/{rid}/{x_sha[:12]}/report.ontology.json", \
            "이 시험의 손은 뒤의 붙이기가 깨진 붙이기의 빈 자리를 쓰게 한다"
        assert failed == [x_raw]
        await db.rollback()
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert (stored["sha256"], stored["file_id"]) == (x_sha, later["file_id"]), "실린 것은 뒤의 붙이기가 굳힌 X 다"
        assert await _package_files(db, sid, rid) == [later["file"]], "파일 행은 뒤의 붙이기 것 하나다"
        path = await _stored_file(db, stored)
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == x_sha, "뒤의 붙이기가 굳힌 꾸러미의 파일을 지웠다"
    finally:
        await _drop(db, u)


# ── 소견의 고장 종류(failure_mode — 해석 어휘 0.6)가 부르는 글이다 · 없으면 제목(사용자 결정 「고장 종류 칸까지 넣어 0.6」) ─────────

def _with_failure_modes(modes: dict[str, str]) -> bytes:
    """0.6 지문을 단 꾸러미 — 소견 key → 고장 종류. 0.3 픽스처는 0.6 어휘로도 통과한다(0.6 은 칸을 더하기만 했다)."""
    pkg = _pkg()
    pkg["vocabulary"].update(version="0.6", sha256=next(s for s, n in op.ACCEPTED.items() if n == op.CANONICAL))
    for o in pkg["objects"]:
        if o["type"] == "cae_finding" and o["key"] in modes:
            o["properties"]["failure_mode"] = modes[o["key"]]
    return _raw(pkg)


@ON_SESSION_LOOP
async def test_a_findings_failure_mode_is_its_calling_text_before_the_title(db, mirror):
    """고장 종류가 있으면 그것이 부르는 글이다 — 코어 고장모드와 맞으면 규칙 선(맞은 글 = 고장 종류), 모르는 값이면 후보 · 못 붙임이고
    제목으로 다시 견주지 않는다. 고장 종류가 없는 소견은 예전처럼 제목으로 부른다.
      finding/1 「Motor」 — 고장모드 cbt:fm-motor 의 이름과 글자 그대로 → 규칙 선
      finding/3 「zz-모르는 고장」 — 제목은 cbt:fm-shock 의 이름과 같지만(제목만이면 규칙 선) 고장 종류가 앞선다 → 못 붙임
      finding/5 「Motor crack」 — 「Motor」 를 품는다 → 후보(cbt:fm-motor), 까닭 · 부르는 글이 보인다
      finding/18 — 고장 종류 없음 → 제목으로 후보(cbt:fm-motor) 그대로"""
    u, rep = await _make(db)
    try:
        b = (await svc.attach_ontology(db, rep, _with_failure_modes(
            {"finding/1": "Motor", "finding/3": "zz-모르는 고장", "finding/5": "Motor crack"})))["bridges"]
        lines = await _lines(db, rep.id)
        got = lines[("finding/1", "cbt:fm-motor")].properties
        assert (got["basis"], got["matched_by"], got["matched_text"], got["matched_from"]) == \
            ("rule", "label", "Motor", "failure_mode"), got
        assert ("finding/3", "cbt:fm-shock") not in lines, "고장 종류가 있으면 제목으로 다시 견주지 않는다"
        view = (await svc.ontology_view(db, rep))["bridges"]
        cands = {c["src_key"]: c for c in view["candidates"]}
        assert cands["finding/5"]["name"] == "Motor crack" and [o["key"] for o in cands["finding/5"]["options"]] == ["cbt:fm-motor"]
        assert cands["finding/18"]["name"] == "Part 18 (PKG\\Motor): peak 0.07 MG", "고장 종류가 없으면 제목으로 부른다"
        assert [o["key"] for o in cands["finding/18"]["options"]] == ["cbt:fm-motor"]
        assert "finding/3" in view["unmatched"]["cae_finding"], view["unmatched"]
        assert [x.get("matched_from") for x in view["lines"] if x["src_key"] == "finding/1"] == ["failure_mode"], view["lines"]
        by = b["by_type"]["cae_finding"]
        assert (by["rule"], by["candidates"]) == (1, 2), by          # 예전(제목만): 규칙 finding/3 · 후보 finding/18
        # 그 규칙 선을 사람 선으로 올리면 규칙이 적은 칸 셋(맞은 칸 · 글 · 부른 칸)을 걷는다
        up = await br.confirm(db, rep, src_key="finding/1", dst_key="cbt:fm-motor", by="o")
        assert up["promoted_rule"] and not {"matched_by", "matched_text", "matched_from"} & set(up["line"]), up["line"]
        assert (await br.remove(db, rep, src_key="finding/1", dst_key="cbt:fm-motor"))["ok"]
        await db.commit()
        assert (await _lines(db, rep.id))[("finding/1", "cbt:fm-motor")].properties["matched_from"] == "failure_mode", \
            "지우면 다시 짓기가 규칙 선을 부른 칸과 함께 다시 긋는다"
        # 고장 종류를 걷은 같은 꾸러미 — 제목으로 돌아간다(규칙 finding/3 · 후보 finding/18)
        b = (await svc.attach_ontology(db, rep, FIX.read_bytes()))["bridges"]
        assert (b["by_type"]["cae_finding"]["rule"], b["by_type"]["cae_finding"]["candidates"]) == (1, 1)
        back = await _lines(db, rep.id)
        assert back[("finding/3", "cbt:fm-shock")].properties["matched_from"] == "title", "제목으로 부르면 부른 칸은 title"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_on_a_finding_records_the_failure_mode_and_counts_a_new_one_as_renamed(db, mirror):
    """사람 선의 `src_label` 은 확정 때 부르던 글이다 — 고장 종류가 있으면 그것. 제목으로 확정한 소견에 다시 반입에서 고장 종류가
    실리면 부르는 글이 바뀐 것이라 renamed 로 센다(같은 것인지 사람이 본다)."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, _with_failure_modes({"finding/5": "Motor crack"}))
        assert (await br.confirm(db, rep, src_key="finding/5", dst_key="cbt:fm-motor", by="o"))["ok"]
        await br.confirm(db, rep, src_key="finding/18", dst_key="cbt:fm-motor", by="o")
        await db.commit()
        lines = await _lines(db, rep.id)
        assert lines[("finding/5", "cbt:fm-motor")].properties["src_label"] == "Motor crack"
        title18 = lines[("finding/18", "cbt:fm-motor")].properties["src_label"]
        b = (await svc.attach_ontology(db, rep, _with_failure_modes({"finding/5": "Motor crack", "finding/18": "motor"})))["bridges"]
        assert b["by_type"]["cae_finding"]["renamed"] == 1, b
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert view["drift"]["renamed"] == [{"relation": "indicates", "src_key": "finding/18", "dst_key": "cbt:fm-motor",
                                             "src_label_then": title18, "src_label_now": "motor"}]
    finally:
        await _drop(db, u)


# ── 이름 바뀐 사람 선은 부르는 이름으로 · 다시 확정하면 풀린다(검토 2차 11-11 항목 8) ───────────────────────────────

@ON_SESSION_LOOP
async def test_renamed_follows_the_name_the_rule_matches_on_and_a_reconfirm_clears_it(db, mirror):
    """renamed 는 규칙이 견주는 칸(파트 name · 소견 title · 캠페인 scenario_kind)으로 센다 — 캠페인 이름(label)만 바뀌고 종류가 그대로면
    같은 다리다. 같은 짝을 다시 확정하면 남긴 이름을 지금 것으로 맞춰(`relabeled`) 그 표시가 풀린다. 예전에는 label 로 견줘 캠페인 이름만
    바뀌어도 renamed 였고, 다시 확정해도 남긴 이름을 안 고쳐 표시가 안 풀렸다."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        c = await br.confirm(db, rep, src_key="campaign", dst_key="cbt:am-drop", by="o")      # 규칙 선을 사람 선으로
        f = await br.confirm(db, rep, src_key="finding/1", dst_key="cbt:fm-motor", by="o")
        await db.commit()
        assert c["ok"] and c["promoted_rule"] and f["ok"]
        lines = await _lines(db, rep.id)
        assert lines[("campaign", "cbt:am-drop")].properties["src_label"] == "drop_all_angle", "캠페인은 종류를 남긴다"
        old_title = lines[("finding/1", "cbt:fm-motor")].properties["src_label"]
        pkg = _pkg()
        for o in pkg["objects"]:
            if o["type"] == "cae_campaign":
                o["label"] = "다른 캠페인 이름"                             # 이름만 — 종류(부르는 칸)는 그대로
            if o["type"] == "cae_finding" and o["key"] == "finding/1":
                o["label"] = o["properties"]["title"] = "다른 소견 제목"
        b = (await svc.attach_ontology(db, rep, _raw(pkg)))["bridges"]
        assert (b["renamed"], b["by_type"]["cae_campaign"]["renamed"], b["by_type"]["cae_finding"]["renamed"]) == (1, 0, 1), b
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert view["drift"]["renamed"] == [{"relation": "indicates", "src_key": "finding/1", "dst_key": "cbt:fm-motor",
                                             "src_label_then": old_title, "src_label_now": "다른 소견 제목"}]

        again = await br.confirm(db, rep, src_key="finding/1", dst_key="cbt:fm-motor", by="other@x")   # 사람이 「같은 것」 이라 한다
        await db.commit()
        assert again["ok"] and again["already"] and again["relabeled"] == {"was": old_title, "now": "다른 소견 제목"}, again
        assert again["bridges"]["renamed"] == 0 and "renamed_from" not in again["line"]
        kept = (await _lines(db, rep.id))[("finding/1", "cbt:fm-motor")].properties
        assert (kept["src_label"], kept["decided_by"]) == ("다른 소견 제목", "other@x")
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert "drift" not in view and view["counts"]["renamed"] == 0
        same = await br.confirm(db, rep, src_key="campaign", dst_key="cbt:am-drop", by="o")
        await db.commit()
        assert same["already"] and "relabeled" not in same, "이름이 그대로면 고칠 것이 없다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_lines_carry_the_confirmed_label_beside_the_visible_name(db, mirror):
    """`lines[]` 의 해석 쪽 이름은 칸 둘이다(사용자 결정 D10 ④) — `src_label` 은 지금 보이는 이름(그대로), `confirmed_label` 은 사람 선을
    확정할 때 남긴 부르는 글(규칙 선은 null). 캠페인은 이름(label)과 부르는 글(scenario_kind)이 처음부터 다르고, 소견은 다시 반입해
    제목이 바뀌면 둘이 갈린다(`renamed_from` 과 같은 글)."""
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert (await br.confirm(db, rep, src_key="campaign", dst_key="cbt:am-drop", by="o"))["ok"]
        f = await br.confirm(db, rep, src_key="finding/1", dst_key="cbt:fm-motor", by="o")
        await db.commit()
        old_title = f["line"]["confirmed_label"]
        assert old_title and f["line"]["src_label"] == old_title, "확정 응답의 선에도 있다 — 확정 때는 둘이 같은 글일 수 있다"
        pkg = _pkg()
        for o in pkg["objects"]:
            if o["type"] == "cae_finding" and o["key"] == "finding/1":
                o["label"] = o["properties"]["title"] = "다른 소견 제목"
        await svc.attach_ontology(db, rep, _raw(pkg))
        lines = {x["src_key"]: x for x in (await svc.ontology_view(db, rep))["bridges"]["lines"]}
        camp = lines["campaign"]
        assert (camp["basis"], camp["confirmed_label"]) == ("human", "drop_all_angle") and camp["src_label"] != "drop_all_angle", camp
        fl = lines["finding/1"]
        assert (fl["src_label"], fl["confirmed_label"], fl["renamed_from"]) == ("다른 소견 제목", old_title, old_title), fl
        rule = lines["part/3"]
        assert rule["basis"] == "rule" and "confirmed_label" in rule and rule["confirmed_label"] is None, rule
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_confirmed_on_an_unnamed_object_is_flagged_once_the_object_gets_a_name(db, mirror):
    """부르는 칸이 빈 해석 객체(단건 심층 리포트의 이름 없는 파트 — 만드는 쪽이 빈 칸을 뺀다)에 확정한 사람 선은 남긴 이름이 빈 글이다.
    다시 반입에서 그 객체에 이름이 생기면 「이름 바뀐 사람 선」 이다 — 빈 글도 확정 때 부르던 이름이다(검토 3차 11-14 F1. 남긴 이름이
    비면 견주지 않아 조용히 지나갔다 — 견주는 칸을 label 에서 부르는 칸으로 바꾼 6cb7ba2 의 퇴행이다. label 은 빈 적이 없었다).
    이름이 빈 채로는 바뀐 것이 아니고, 같은 짝을 다시 확정하면 지금 이름으로 맞춰 풀린다."""
    u, rep = await _make(db)
    try:
        bare = _pkg()
        for o in bare["objects"]:
            if o["type"] == "cae_part" and o["key"] == "part/5":
                o["label"] = "Part 5"
                del o["properties"]["name"]
        first = (await svc.attach_ontology(db, rep, _raw(bare)))["bridges"]
        assert first["by_type"]["cae_part"]["unnamed"] == 1, first
        got = await br.confirm(db, rep, src_key="part/5", dst_key="cbt:subpkg", by="o")
        await db.commit()
        assert got["ok"] and (await _lines(db, rep.id))[("part/5", "cbt:subpkg")].properties["src_label"] == ""
        again = await br.confirm(db, rep, src_key="part/5", dst_key="cbt:subpkg", by="o")      # 이름이 빈 채로 다시 확정 — 그대로다
        await db.commit()
        assert again["already"] and "relabeled" not in again, again
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert "drift" not in view and view["counts"]["renamed"] == 0, "이름이 그대로 비어 있는데 바뀌었다고 했다"
        assert "renamed_from" not in next(x for x in view["lines"] if x["src_key"] == "part/5")

        b = (await svc.attach_ontology(db, rep, FIX.read_bytes()))["bridges"]                   # 같은 key 의 파트에 이름이 생긴다
        assert (b["human"], b["renamed"], b["by_type"]["cae_part"]["renamed"]) == (1, 1, 1), b
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert view["drift"]["renamed"] == [{"relation": "maps_to", "src_key": "part/5", "dst_key": "cbt:subpkg",
                                             "src_label_then": "", "src_label_now": "PKG\\PKG 3"}], view.get("drift")
        ln = next(x for x in view["lines"] if x["src_key"] == "part/5")
        assert (ln["basis"], ln["src_label"], ln["renamed_from"]) == ("human", "PKG\\PKG 3", ""), ln

        same = await br.confirm(db, rep, src_key="part/5", dst_key="cbt:subpkg", by="other@x")   # 사람이 「같은 것」 이라 한다
        await db.commit()
        assert same["ok"] and same["already"] and same["relabeled"] == {"was": "", "now": "PKG\\PKG 3"}, same
        assert same["bridges"]["renamed"] == 0 and "renamed_from" not in same["line"]
        view = (await svc.ontology_view(db, rep))["bridges"]
        assert "drift" not in view and view["counts"]["renamed"] == 0
    finally:
        await _drop(db, u)


# ── 끝이 거울에 없는 우리 별칭도 엇갈림이다(검토 2차 11-11 항목 9) ─────────────────────────────────────────

def test_an_alias_whose_target_is_not_in_the_mirror_is_a_disagreement():
    """우리 별칭의 끝이 따라갈 곳 없이 사라졌으면(지워짐) 사람이 그 글을 그 객체로 정했다는 기록이다 — 다른 칸이 한 객체로 맞아도 규칙 선이
    아니라 후보다. 그 끝은 까닭 · 처지와 함께 후보 맨 앞이다(D10 ① — 확정은 못 한다). 다른 데 맞는 것이 없어도 그 끝이 후보다."""
    p = _pool(objs={"Q1": "Holder"})
    p.stray["Holder"] = "Q-gone"
    p.ends["Q-gone"] = ("옛 홀더", "gone", "허브에서 지워졌다")
    got = br.match(p, "Holder")
    assert got["verdict"] == "candidates" and "key" not in got
    assert [(o["key"], o["label"], o.get("dst_state")) for o in got["options"]] == [("Q-gone", "옛 홀더", "gone"), ("Q1", "Holder", None)]
    assert "허브에서 지워졌다" in got["options"][0]["why"] and got["options"][1]["why"] == br._WHY_STRAY.format(key="Q-gone") + "(이름)"
    p.stray["Lone"] = "Q-gone"
    lone = br.match(p, "Lone")
    assert lone["verdict"] == "candidates" and [o["key"] for o in lone["options"]] == ["Q-gone"], lone


@ON_SESSION_LOOP
@pytest.mark.parametrize("reuse", ["live", "deprecated", "deleted", "merged"])
async def test_a_deprecated_or_deleted_row_reusing_an_old_key_does_not_hide_the_rename(db, reuse):
    """사용자 결정 12-03 13e — 허브가 X → N 으로 key 를 바꾼 뒤 X 를 다시 쓴 행이 그만 쓴(deprecated) 것이면 바뀐 이름을 가리지 않는다(살아
    있는 객체가 정한다 — 11-12). 지워진 것이면 바뀐 이름을 따른다. 그래서 X 라는 글은 살아 있는 N 에 규칙 선이다. 예전엔 어떤 허브 행이든
    그 key 로 있으면 이름 바뀜을 빼서 그만 쓴 X 에 규칙 선(deprecated), 지워진 X 면 못 붙임이었다. 살아 있는 X 가 다시 쓰면 지금 key 다 —
    예전 그대로 X 에 잇는다. 합쳐진 X(`merged_into`)는 가린다(사용자 결정 12-04 「합친 재사용은 이름 바뀜을 가린다」) — X 는 합쳐진 그 행의
    key 라 N 에 「옛 key」 로 긋지 않는다(합쳐진 코어 객체의 key 글은 예전처럼 규칙 선이 없다 — 따라가는 것은 우리 별칭뿐이다, D10 ①)."""
    t = ulid.new().str.lower()
    old, new = f"cbt:13e-old-{t}", f"cbt:13e-new-{t}"
    other = f"cbt:13e-into-{t}"
    try:
        db.add(OntoObject(type_slug="part", key=new, label=f"13e 새 {t}", status="active", source=SOURCE_HUB))
        if reuse == "merged":
            db.add(OntoObject(type_slug="part", key=other, label=f"13e 합친 곳 {t}", status="active", source=SOURCE_HUB))
        db.add(OntoObject(type_slug="part", key=old, label=f"13e 다시 쓴 {t}", source=SOURCE_HUB,
                          status="deprecated" if reuse == "deprecated" else "active",
                          deleted=reuse in ("deleted", "merged"), merged_into=other if reuse == "merged" else None))
        db.add(OntoPreviousKey(type_slug="part", old_key=old, key=new))
        await db.commit()
        renamed = await onto_svc.renamed_keys(db, "part")
        hit = br.match(await br._pool(db, "part"), old)
        if reuse == "live":
            assert old not in renamed and await onto_svc.current_key(db, "part", old) == old
            assert (hit["verdict"], hit["key"], hit["matched_by"]) == ("rule", old, "key"), hit
        elif reuse == "merged":
            assert old not in renamed and await onto_svc.current_key(db, "part", old) == old
            assert hit["verdict"] != "rule" and new not in [o.get("key") for o in hit["options"]], hit
        else:
            assert renamed[old] == new and await onto_svc.current_key(db, "part", old) == new, renamed.get(old)
            assert (hit["verdict"], hit["key"], hit["matched_by"]) == ("rule", new, "previous_key"), hit
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key.in_([old, new, other]), OntoObject.report_id.is_(None)))
        await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key == old))
        await db.commit()


@ON_SESSION_LOOP
async def test_a_stray_alias_turns_an_exact_line_into_a_candidate(db, mirror):
    """실물 꾸러미로 — part/3(PCB\\PCB)은 이름으로 cbt:pcb 에 규칙 선이었다. 같은 글을 받은 적 없는 key 로 가리키는 우리 별칭이 생기면
    규칙 선이 아니라 후보다(그 끝이 맨 앞 — D10 ①). 허브가 key 를 바꿔 옛 key 를 가리키는 별칭은 지금 key 로 따라간다 — 그 글의 이름이
    다른 객체와 같으면 둘이 엇갈려 후보다(예전엔 옛 key 를 따라가지 않아 끝이 없는 별칭으로 봤다)."""
    gone = ("part", "cbt:gone-pcb")
    u, rep = await _make(db)
    try:
        db.add(OntoAlias(type_slug="part", alias="PCB\\PCB", key=gone[1], source="manual", confirmed_by="test", note=TAG))
        db.add(OntoObject(type_slug="part", key="cbt:holder", label="CBT Holder", status="active", source=SOURCE_HUB))
        db.add(OntoObject(type_slug="part", key="cbt:holder-new", label="새 key 홀더", status="active", source=SOURCE_HUB))
        db.add(OntoPreviousKey(type_slug="part", old_key="cbt:holder-old", key="cbt:holder-new"))
        db.add(OntoAlias(type_slug="part", alias="CBT Holder", key="cbt:holder-old", source="manual", confirmed_by="test",
                         note=TAG))
        await db.commit()
        got = await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert _flat(got["bridges"]) == {**EXPECT, "rule": EXPECT["rule"] - 1, "candidates": EXPECT["candidates"] + 1}, got["bridges"]
        assert ("part/3", "cbt:pcb") not in await _lines(db, rep.id)
        view = (await svc.ontology_view(db, rep))["bridges"]
        c = next(x for x in view["candidates"] if x["src_key"] == "part/3")
        assert [(o["key"], o.get("dst_state")) for o in c["options"]][:2] == [(gone[1], "unknown"), ("cbt:pcb", None)], c
        assert c["options"][1]["why"] == br._WHY_STRAY.format(key=gone[1]) + "(이름)" and "받은 적이 없습니다" in c["options"][0]["why"]
        hit = br.match(await br._pool(db, "part"), "CBT Holder")
        assert hit["verdict"] == "candidates" and [o["key"] for o in hit["options"]] == ["cbt:holder", "cbt:holder-new"], hit
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key.in_(["cbt:holder", "cbt:holder-new"]),
                                                  OntoObject.report_id.is_(None)))
        await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key == "cbt:holder-old"))
        await db.commit()
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_alias_follows_a_merged_core_object_and_a_deleted_end_is_a_candidate_it_cannot_confirm(db, mirror):
    """사용자 결정 D10 ① — 우리 별칭의 끝이 허브에서 합쳐졌으면 합친 곳으로 따라가 규칙 선(맞은 칸 alias)이고, 지워졌으면 그 끝을 까닭 ·
    `dst_state: gone` 과 함께 후보로 보인다(저절로 잇지 않는다). 그 끝을 확정하면 거절이다(허브에서 사용 안 함 — 422)."""
    extra = ["cbt:merged-from", "cbt:merged-into", "cbt:deleted-end"]
    u, rep = await _make(db)
    try:
        db.add(OntoObject(type_slug="part", key="cbt:merged-into", label="합친 곳", status="active", source=SOURCE_HUB))
        db.add(OntoObject(type_slug="part", key="cbt:merged-from", label="합쳐진 것", status="active", source=SOURCE_HUB,
                          deleted=True, merged_into="cbt:merged-into"))
        db.add(OntoObject(type_slug="part", key="cbt:deleted-end", label="지운 것", status="active", source=SOURCE_HUB, deleted=True))
        db.add(OntoAlias(type_slug="part", alias="PKG\\PKG 2", key="cbt:merged-from", source="manual", confirmed_by="test", note=TAG))
        db.add(OntoAlias(type_slug="part", alias="PKG\\PKG 5", key="cbt:deleted-end", source="manual", confirmed_by="test", note=TAG))
        await db.commit()
        pool = await br._pool(db, "part")
        assert pool.ours["PKG\\PKG 2"] == "cbt:merged-into" and "PKG\\PKG 5" in pool.stray
        got = br.match(pool, "PKG\\PKG 2")
        assert (got["verdict"], got["key"], got["matched_by"]) == ("rule", "cbt:merged-into", "alias"), got
        dead = br.match(pool, "PKG\\PKG 5")
        assert dead["verdict"] == "candidates" and [(o["key"], o["label"], o["dst_state"]) for o in dead["options"]][:1] == \
            [("cbt:deleted-end", "지운 것", "gone")], dead
        assert "허브에서 지워졌습니다" in dead["options"][0]["why"]
        await svc.attach_ontology(db, rep, FIX.read_bytes())         # part/14 = PKG\\PKG 2 · part/7 = PKG\\PKG 5
        assert ("part/14", "cbt:merged-into") in await _lines(db, rep.id), "합친 곳으로 따라간 별칭이 규칙 선이 아니다"
        view = (await svc.ontology_view(db, rep))["bridges"]
        c = next(x for x in view["candidates"] if x["src_key"] == "part/7")
        assert (c["options"][0]["key"], c["options"][0]["dst_state"]) == ("cbt:deleted-end", "gone"), c
        r = await br.confirm(db, rep, src_key="part/7", dst_key="cbt:deleted-end", by="o")
        assert (r["ok"], r["status"], r["error"]) == (False, 422, "inactive"), r
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key.in_(extra), OntoObject.report_id.is_(None)))
        await db.commit()
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_an_alias_end_merged_into_a_dead_object_is_a_merged_candidate_that_names_the_chain(db):
    """우리 별칭의 끝 A 가 B 로 합쳐졌는데 B 가 살아 있지 않으면(지워짐 · 받은 적 없음) 그 끝은 후보 맨 앞이다 — `dst_state` 는 그 끝의 처지
    (merged), 이름은 A 의 것, 까닭은 줄을 다 말한다(「'A' 는 'B' 로 합쳐졌고 'B' 는 허브에서 지워졌다」). 예전엔 마지막에 본 행(B)의 처지 ·
    이름을 실어 dst_state gone 에 B 의 이름, 까닭은 「'A' 는 허브에서 지워졌다」 였다(검토 rv_beta2 탐침 2 — 첫 걸음을 잃었다)."""
    keys = ["cbt:mfrom-a", "cbt:mto-gone", "cbt:mfrom-b"]
    try:
        db.add(OntoObject(type_slug="part", key="cbt:mfrom-a", label="합쳐진 것 A", status="active", source=SOURCE_HUB,
                          deleted=True, merged_into="cbt:mto-gone"))
        db.add(OntoObject(type_slug="part", key="cbt:mto-gone", label="지운 합친 곳", status="active", source=SOURCE_HUB,
                          deleted=True))
        db.add(OntoObject(type_slug="part", key="cbt:mfrom-b", label="합쳐진 것 B", status="active", source=SOURCE_HUB,
                          deleted=True, merged_into="cbt:mto-never"))
        db.add(OntoAlias(type_slug="part", alias="별칭 갈 곳 지움", key="cbt:mfrom-a", source="manual", confirmed_by="test", note=TAG))
        db.add(OntoAlias(type_slug="part", alias="별칭 갈 곳 없음", key="cbt:mfrom-b", source="manual", confirmed_by="test", note=TAG))
        await db.commit()
        pool = await br._pool(db, "part")
        for text, key, label, tail in (("별칭 갈 곳 지움", "cbt:mfrom-a", "합쳐진 것 A", "'cbt:mto-gone' 는 허브에서 지워졌습니다"),
                                       ("별칭 갈 곳 없음", "cbt:mfrom-b", "합쳐진 것 B", "'cbt:mto-never' 는 받은 적이 없습니다")):
            got = br.match(pool, text)
            head = got["options"][0]
            assert got["verdict"] == "candidates" and (head["key"], head["label"], head["dst_state"]) == (key, label, "merged"), got
            to = tail.split(" 는 ")[0]
            assert head["why"] == br._WHY_DEAD_END.format(key=key, said=f"{to} 로 합쳐졌고 {tail}"), head["why"]
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key.in_(keys), OntoObject.report_id.is_(None)))
        await db.execute(delete(OntoAlias).where(OntoAlias.note == TAG, OntoAlias.key.in_(keys)))
        await db.commit()


def test_follow_keeps_every_key_it_passed_and_the_last_dead_row():
    """`_follow` 는 지나온 key 를 다 돌려준다 — 까닭 글이 첫 걸음부터 말하려면 그 줄이 있어야 한다(바뀐 key 는 지금 key 로, 돌면 다시 만난
    key 까지)."""
    class Row:
        def __init__(self, key, merged_into=None):
            self.key, self.label, self.merged_into = key, key.upper(), merged_into
            self.deleted, self.hidden, self.moved_to, self.status = True, False, None, "active"
    dead = {"A": Row("A", "B"), "B": Row("B")}
    end, path, last = br._follow("A", {}, {}, dead)
    assert (end, path, last.key) == (None, ["A", "B"], "B")
    assert br._follow("A0", {"C": "씨"}, {"A0": "A", "B": "C"}, dead)[:2] == ("C", ["A", "C"]), "바뀐 key 는 지금 key 로"
    loop = {"A": Row("A", "B"), "B": Row("B", "A")}
    end, path, last = br._follow("A", {}, {}, loop)
    assert (end, path, last.key) == (None, ["A", "B", "A"], "B")
    assert br.dead_end_said(path[1:], br.hub_state(last)).endswith("살아 있는 끝에 닿지 않습니다(돌거나 너무 깁니다)")
    end, path, last = br._follow("Z", {}, {}, dead)
    assert (end, path, last) == (None, ["Z"], None) and br.dead_end_said(path[1:], br.hub_state(last)) == "받은 적이 없습니다"


# ── 사람 다리 선의 끝 — key 만 바뀌면 따라가고, 지워지거나 합쳐지거나 옮겨지면 남아서 dst_state 로 말한다(사용자 결정 D10 ②) ─────────

@ON_SESSION_LOOP
async def test_a_human_line_whose_core_end_is_gone_merged_or_moved_stays_and_says_so(db, mirror):
    """사람 선의 코어 끝이 허브에서 합쳐지거나(merged) 다른 타입으로 옮겨지거나(moved) 사용 안 함이 되면(gone) 선은 남고(지우지 않는다 ·
    합친 곳으로 옮기지 않는다) 보기의 `dst_state` 가 과제 `task_state` 와 같은 낱말로 말한다. 행째 사라졌으면 unknown. 살아 있으면 null."""
    from app.modules.ontology.services import hub_state
    key = "cbt:st-end"
    u, rep = await _make(db)
    try:
        db.add(OntoObject(type_slug="part", key=key, label="처지 시험", status="active", source=SOURCE_HUB))
        await db.commit()
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert (await br.confirm(db, rep, src_key="part/6", dst_key=key, by="o"))["ok"]
        await db.commit()

        async def state() -> dict:
            v = (await svc.ontology_view(db, rep))["bridges"]
            line = next(x for x in v["lines"] if x["src_key"] == "part/6")
            return {k: line[k] for k in ("dst_key", "dst_active", "dst_state", "basis")}

        assert await state() == {"dst_key": key, "dst_active": True, "dst_state": None, "basis": "human"}
        row = (await db.execute(select(OntoObject).where(OntoObject.key == key, OntoObject.report_id.is_(None)))).scalar_one()
        for change, want in (({"deleted": True, "merged_into": "cbt:metal-a"}, "merged"),
                             ({"merged_into": None, "moved_to": "part_role"}, "moved"),
                             ({"moved_to": None}, "gone"), ({"hidden": True}, "hidden")):
            for k, v in change.items():
                setattr(row, k, v)
            await db.commit()
            assert hub_state(row) == want
            assert await state() == {"dst_key": key, "dst_active": False, "dst_state": want, "basis": "human"}, want
        await db.delete(row)
        await db.commit()
        assert (await state())["dst_state"] == "unknown", "행째 사라진 끝은 받은 적 없는 것과 같다"
        assert (await br.remove(db, rep, src_key="part/6", dst_key=key))["ok"], "그런 사람 선도 지울 수 있다"
        await db.commit()
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key == key, OntoObject.report_id.is_(None)))
        await db.commit()
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_follows_its_core_end_when_the_hub_changes_the_key(db, mirror):
    """허브가 코어 끝의 key 를 바꾸면(식별자 바뀜 — 같은 것이다) 받기 뒤 층 2(`reflect_after_sync`)가 사람 선의 끝을 새 key 로 옮긴다 —
    보기에서 살아 있는 끝이 된다. 같은 해석 객체에서 새 key 로 가는 선이 이미 있으면 사람 선은 옛 줄을 지우고, 규칙 선은 지우고 사람 선을
    옮긴다(사람이 이긴다)."""
    from app.modules.ontology import services as onto
    old, new, fm_old, fm_new = "cbt:ren-old", "cbt:ren-new", "cbt:fm-ren-old", "cbt:fm-ren-new"
    u, rep = await _make(db)
    rid = rep.id
    try:
        db.add(OntoObject(type_slug="part", key=old, label="이름 바뀔 부품", status="active", source=SOURCE_HUB))
        for k in (fm_old, fm_new):
            db.add(OntoObject(type_slug="failure_mode", key=k, label=k, status="active", source=SOURCE_HUB))
        await db.commit()
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        assert (await br.confirm(db, rep, src_key="part/5", dst_key=old, by="o", note="메모"))["ok"]
        assert (await br.confirm(db, rep, src_key="finding/7", dst_key=fm_old, by="o"))["ok"]
        assert (await br.confirm(db, rep, src_key="finding/7", dst_key=fm_new, by="o"))["ok"]     # 새 key 의 사람 선이 이미 있다
        assert (await br.confirm(db, rep, src_key="finding/9", dst_key=fm_old, by="o"))["ok"]
        db.add(OntoRelation(relation="indicates", src_type="cae_finding", src_key=f"{rid}/finding/9", dst_type="failure_mode",
                            dst_key=fm_new, properties={"basis": "rule", "matched_by": "label", "matched_text": "x"},
                            source="self", deleted=False, report_id=rid))                       # 새 key 의 규칙 선이 이미 있다
        await db.commit()
        # 허브가 key 를 바꿨다 — 층 1 이 남기는 꼴(행의 key 가 바뀌고 옛 key → 새 key)
        (await db.execute(select(OntoObject).where(OntoObject.key == old, OntoObject.report_id.is_(None)))).scalar_one().key = new
        await db.execute(delete(OntoObject).where(OntoObject.key == fm_old, OntoObject.report_id.is_(None)))
        db.add(OntoPreviousKey(type_slug="part", old_key=old, key=new))
        db.add(OntoPreviousKey(type_slug="failure_mode", old_key=fm_old, key=fm_new))
        await db.commit()
        assert len([x for x in await br.renamed_human_ends(db) if x[1] == rid]) == 3

        await onto.reflect_after_sync(db)
        lines = {(k, d): e for (k, d), e in (await _lines(db, rid)).items()}
        assert (("part/5", new) in lines and ("part/5", old) not in lines), sorted(lines)
        assert (lines[("part/5", new)].properties["basis"], lines[("part/5", new)].properties["note"]) == ("human", "메모")
        assert [d for (k, d) in lines if k == "finding/7"] == [fm_new], "같은 짝의 사람 선이 있으면 옛 줄을 지운다"
        assert [(d, lines[(k, d)].properties["basis"]) for (k, d) in lines if k == "finding/9"] == [(fm_new, "human")], \
            "같은 짝의 규칙 선은 지우고 사람 선을 옮긴다"
        # 굳히지 않는다 — 층 2 는 공유 DB 의 다른 과제 이름 바뀜도 함께 옮긴다(시험이 남의 것을 굳히면 안 된다). 같은 세션으로 본다
        v = (await svc.ontology_view(db, rep))["bridges"]
        ln = next(x for x in v["lines"] if x["src_key"] == "part/5")
        assert (ln["dst_key"], ln["dst_active"], ln["dst_state"]) == (new, True, None), ln
        assert not [x for x in await br.renamed_human_ends(db) if x[1] == rid], "다 옮겼다"
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key.in_([old, new, fm_old, fm_new]), OntoObject.report_id.is_(None)))
        await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.in_([old, fm_old])))
        await db.commit()
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_dropped_onto_an_existing_pair_hands_its_memo_over(db, mirror):
    """허브가 코어 끝의 key 를 바꿨는데 같은 해석 객체에서 새 key 로 가는 사람 선이 이미 있으면 옛 줄을 지운다 — 그때 옛 줄의 메모를 버리지
    않는다. 남는 줄에 메모가 없으면 옛 줄의 메모 · 쓴 사람을 한 벌로 옮기고(쓴 사람이 안 적힌 옛 메모는 그대로 안 적힌 채 — 관리자만 본다),
    둘 다 있으면 남는 줄 것 그대로다(덧붙이지 않는다). 확정한 사람은 남는 줄 것이다. 예전엔 옛 줄의 메모 · 쓴 사람 · 확정한 사람이 말없이
    사라졌다(검토 rv_beta2)."""
    from app.modules.ontology import services as onto
    old, new = "cbt:fm-memo-old", "cbt:fm-memo-new"
    u, rep = await _make(db)
    rid = rep.id
    try:
        for k in (old, new):
            db.add(OntoObject(type_slug="failure_mode", key=k, label=k, status="active", source=SOURCE_HUB))
        await db.commit()
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        # finding/7 — 옛 줄에만 메모 · finding/9 — 둘 다 메모 · finding/11 — 옛 줄에만 쓴 사람이 안 적힌 메모(그 칸을 두기 전의 행)
        for src, (old_by, old_note), (new_by, new_note) in (("finding/7", ("o@x", "옛 메모"), ("p@x", "")),
                                                             ("finding/9", ("o@x", "옛 메모"), ("p@x", "새 메모")),
                                                             ("finding/11", ("o@x", "쓴 사람 없는 메모"), ("p@x", ""))):
            assert (await br.confirm(db, rep, src_key=src, dst_key=old, by=old_by, note=old_note))["ok"]
            assert (await br.confirm(db, rep, src_key=src, dst_key=new, by=new_by, note=new_note))["ok"]
        legacy = (await _lines(db, rid))[("finding/11", old)]
        legacy.properties = {k: v for k, v in legacy.properties.items() if k != "note_by"}
        await db.commit()
        await db.execute(delete(OntoObject).where(OntoObject.key == old, OntoObject.report_id.is_(None)))
        db.add(OntoPreviousKey(type_slug="failure_mode", old_key=old, key=new))
        await db.commit()

        await onto.reflect_after_sync(db)
        lines = await _lines(db, rid)
        memo = {k: {f: lines[(k, new)].properties.get(f) for f in ("note", "note_by", "decided_by")}
                for k in ("finding/7", "finding/9", "finding/11")}
        assert not [k for k in lines if k[1] == old and k[0] in memo], "옛 줄이 남았다"
        assert memo == {"finding/7": {"note": "옛 메모", "note_by": "o@x", "decided_by": "p@x"},
                        "finding/9": {"note": "새 메모", "note_by": "p@x", "decided_by": "p@x"},
                        "finding/11": {"note": "쓴 사람 없는 메모", "note_by": None, "decided_by": "p@x"}}, memo
    finally:
        await db.rollback()
        await db.execute(delete(OntoObject).where(OntoObject.key.in_([old, new]), OntoObject.report_id.is_(None)))
        await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key == old))
        await db.commit()
        await _drop(db, u)


# ── 사람 다리 선도 판 · 별칭과 같은 규칙 — 이름 바뀜을 처음 받기 전에 그 끝을 얻은 선만 따라간다(사용자 결정 12-04 「같은 규칙으로」) ────

async def _core(db, type_slug: str, *rows: dict) -> None:
    """허브 한 쪽을 실제 수신부(층 1)로 받는다 — 옛 → 새 짝의 처음 받은 때(`seen_at`)가 층 1 이 찍는 그대로다."""
    await sp_core.save_rows(db, type_slug, [{"status": "active", "updated_at": "T1", "label": r["key"], **r} for r in rows])


@ON_SESSION_LOOP
@pytest.mark.parametrize("how,blip", [("new", "hidden"), ("new", "deprecated"), ("new", "deleted"), ("promote", "hidden")])
async def test_a_human_line_confirmed_in_the_reuse_period_stays_when_the_reuse_blinks(db, mirror, how, blip):
    """허브가 코어 part A 를 B 로 바꾸면 그 전에 확정한 사람 선(원래 A)은 B 로 간다. 허브가 A 를 다시 쓴 뒤 사람이 A 로 확정한 선(재사용
    기간)은 다시 쓴 객체의 것이라, 다시 쓴 A 가 받기 한 번 동안 안 보이거나(hidden) 그만 쓰거나(deprecated) 그냥 지워져도 B 로 가지 않는다.
    이름 바뀜 전에 그어 둔 규칙 선을 재사용 기간에 사람 선으로 올려도(`promote`) 그때가 그 선이 끝을 얻은 때다(규칙 선을 그은 때가 아니다).
    예전엔 이름 풀기의 가림(`renamed_keys`)으로 골라 재사용이 깜빡이는 받기에 그 선을 B 로 옮겼다(되돌리지 못한다 — 판 · 별칭의 ② 와 같은
    꼴)."""
    t = ulid.new().str.lower()
    a, b = f"cbt:ru-a-{t}", f"cbt:ru-b-{t}"
    src = "part/6" if how == "new" else "part/7"
    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a, "label": "PKG\\PKG 5"})                      # part/7 의 이름 — 규칙 선이 A 로 선다
        assert (await br.confirm(db, rep, src_key="part/5", dst_key=a, by="o"))["ok"]       # 원래 A — 이름 바뀜 전
        assert (await _lines(db, rid))[("part/7", a)].properties["basis"] == "rule"
        await _core(db, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto_svc.reflect_after_sync(db)
        await _core(db, "part", {"key": a, "label": "다시 쓴 A", "updated_at": "T3"})              # 허브가 A 를 다시 쓴다
        got = await br.confirm(db, rep, src_key=src, dst_key=a, by="o")                    # 재사용 기간의 선
        assert got["ok"] and got["promoted_rule"] == (how == "promote"), got
        if blip == "hidden":
            await sp_core.save_rows(db, "part", [{"key": a, "hidden": True, "updated_at": "T4"}])
        else:
            await _core(db, "part", {"key": a, "label": "다시 쓴 A", "updated_at": "T4",
                                     **({"status": "deprecated"} if blip == "deprecated" else {"deleted": True})})
        got = await onto_svc.reflect_after_sync(db)
        lines = await _lines(db, rid)
        assert (src, a) in lines and (src, b) not in lines, (f"재사용이 {blip} 인 받기에 재사용 기간의 선을 B 로 옮겼다", sorted(lines), got)
        assert ("part/5", b) in lines and ("part/5", a) not in lines, sorted(lines)
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("reuse", ["live", "merged"])
async def test_a_human_line_confirmed_before_the_rename_follows_it_when_the_reuse_arrives_with_it(db, mirror, reuse):
    """이름 바뀜(A → B)과 옛 key 를 다시 쓴 행(살아 있거나 합쳐진 A)이 반영 한 번 사이에 함께 와도(반영이 미뤄졌거나 오래 안 받았다) 그 전에
    확정한 사람 선은 B 로 간다. 예전엔 다시 쓴 행이 이름 바뀜을 가려 원래 선이 다시 쓴 A 에 남았다(보기에는 다시 쓴 A 의 이름 · 처지로 —
    판 · 별칭의 ① 과 같은 꼴)."""
    t = ulid.new().str.lower()
    a, b, c = f"cbt:rt-a-{t}", f"cbt:rt-b-{t}", f"cbt:rt-c-{t}"
    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a}, {"key": c})
        assert (await br.confirm(db, rep, src_key="part/5", dst_key=a, by="o", note="원래 A"))["ok"]
        await _core(db, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _core(db, "part", {"key": a, "label": "다시 쓴 A", "updated_at": "T3"})
        if reuse == "merged":
            await _core(db, "part", {"key": a, "deleted": True, "merged_into": c, "updated_at": "T4"})
        got = await onto_svc.reflect_after_sync(db)
        lines = await _lines(db, rid)
        assert ("part/5", b) in lines and ("part/5", a) not in lines, ("원래 A 의 사람 선이 다시 쓴 A 에 남았다", sorted(lines), got)
        assert lines[("part/5", b)].properties["note"] == "원래 A"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_confirmed_while_the_old_key_resolves_to_the_rename_follows_it(db, mirror):
    """읽기 ⓑ(사용자 결정 12-04) — 이름 바뀜을 받은 뒤라도 그 옛 key 가 바뀐 이름으로 풀리던 때(다시 쓴 행이 그만 쓴 것이라 가리지 못한다)
    그 key 로 확정한 사람 선은 이름 바뀜의 것이다 — 다음 반영이 B 로 옮긴다. 다시 쓴 행이 살아 있을 때 확정한 선은 남는다(위 시험)."""
    t = ulid.new().str.lower()
    a, b = f"cbt:rb-a-{t}", f"cbt:rb-b-{t}"
    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a})
        await _core(db, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto_svc.reflect_after_sync(db)
        await _core(db, "part", {"key": a, "label": "그만 쓴 A", "status": "deprecated", "updated_at": "T3"})
        assert await onto_svc.current_key(db, "part", a) == b
        assert (await br.confirm(db, rep, src_key="part/6", dst_key=a, by="o"))["ok"]       # 거울에 있으니 확정된다
        await onto_svc.reflect_after_sync(db)
        lines = await _lines(db, rid)
        assert ("part/6", b) in lines and ("part/6", a) not in lines, sorted(lines)
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_moved_onto_an_old_name_of_another_object_stays_there(db, mirror):
    """옮긴 선은 옮긴 때를 새로 찍는다 — 허브가 B 를 X 로 바꾼 뒤(B → X) A 를 B 로 바꾸면(A 가 B 라는 옛 이름을 다시 쓴다) A 의 사람 선은
    B 로 가고 거기 남는다. 층 1 은 이제 B → X 짝을 남기므로(짝 지우기를 좁혔다) 옮긴 때를 안 찍으면 그 선은 확정 때(B → X 를 받기 전)로
    그 짝을 따라 X 로 끌려간다."""
    t = ulid.new().str.lower()
    a, b, x = f"cbt:rm-a-{t}", f"cbt:rm-b-{t}", f"cbt:rm-x-{t}"
    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a}, {"key": b})
        assert (await br.confirm(db, rep, src_key="part/5", dst_key=a, by="o"))["ok"]
        await _core(db, "part", {"key": x, "renamed_from": b, "previous_keys": [b], "updated_at": "T2"})
        await onto_svc.reflect_after_sync(db)
        await _core(db, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T3"})
        await onto_svc.reflect_after_sync(db)
        assert ("part/5", b) in await _lines(db, rid)
        await onto_svc.reflect_after_sync(db)                                               # 다음 받기
        lines = await _lines(db, rid)
        assert ("part/5", b) in lines and ("part/5", x) not in lines, sorted(lines)
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_two_human_lines_of_a_finding_keep_their_ends_when_another_end_takes_the_old_name(db, mirror):
    """다대다(소견 indicates) — 한 소견이 고장모드 A 와 X 로 사람 선을 둘 가졌는데 허브가 A 를 B 로, 반영 전에 X 를 A 로 바꾸면 A 의 선은 B 로,
    X 의 선은 A 로 간다. 이름 바뀜을 받은 차례로 옮긴다 — X 의 선이 먼저 A 로 오면 원래 A 의 선과 한 줄로 접혀 둘 중 하나를 잃었다."""
    t = ulid.new().str.lower()
    fa, fb, fx = f"cbt:fm-ra-{t}", f"cbt:fm-rb-{t}", f"cbt:fm-rx-{t}"
    u, rep = await _make(db)
    rid = rep.id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "failure_mode", {"key": fa}, {"key": fx})
        assert (await br.confirm(db, rep, src_key="finding/7", dst_key=fx, by="o"))["ok"]   # 먼저 그은 선(id 가 작다)
        assert (await br.confirm(db, rep, src_key="finding/7", dst_key=fa, by="o"))["ok"]
        await _core(db, "failure_mode", {"key": fb, "renamed_from": fa, "previous_keys": [fa], "updated_at": "T2"})
        await _core(db, "failure_mode", {"key": fa, "renamed_from": fx, "previous_keys": [fx], "updated_at": "T3"})
        got = await onto_svc.reflect_after_sync(db)
        assert sorted(d for (k, d) in await _lines(db, rid) if k == "finding/7") == sorted([fa, fb]), got
    finally:
        await _drop(db, u)


# ── 리포트를 지우면 그 꾸러미 파일도(검토 2차 11-11) ─────────────────────────────────────────────────────

@ON_SESSION_LOOP
async def test_deleting_a_report_removes_its_package_files(db):
    """꾸러미 파일(`ontology/<리포트 id>/…`)은 그 리포트의 것이다 — 리포트를 지우면 행 · 디스크가 함께 사라진다(예전에는 세션에 남았다).
    같은 세션의 다른 리포트 꾸러미는 그대로다."""
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        other = ImpactReport(id=ulid.new().str, session_id=sid, user_id=uid, kind="sphere", n_cases=2,
                             source_file_id=rep.source_file_id, label="곁 리포트")
        db.add(other)
        await db.flush()
        for o in _pkg()["objects"]:
            if o["type"] == "cae_run":
                db.add(ImpactCase(report_id=other.id, case_key=o["properties"]["case_key"],
                                  identity={"angle": {"name": o["label"]}}))
        await db.commit()
        await svc.attach_ontology(db, other, FIX.read_bytes())
        assert len(await _package_files(db, sid, rid)) == 1 and len(_disk_files(uid, sid, rid)) == 1
        await svc.delete_report(db, rep)
        assert await _package_files(db, sid, rid) == [] and _disk_files(uid, sid, rid) == []
        assert len(await _package_files(db, sid, other.id)) == 1 and len(_disk_files(uid, sid, other.id)) == 1
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_delete_whose_commit_fails_keeps_the_package_file(db, monkeypatch):
    """지우기의 커밋이 깨지면 리포트 · 꾸러미 파일 행이 그대로이므로 디스크의 꾸러미 파일도 그대로여야 한다 — 예전에는 커밋 전에 디스크에서
    먼저 지워 행만 남았고, 같은 바이트를 다시 붙여도 「이미 실은 꾸러미」 라 파일이 돌아오지 않았다(검토 3차 11-14 결함 10). 원본 HTML 도
    같다 — 예전엔 커밋 앞에서 지워 리포트는 있는데 원본(시계열 다시 읽기의 자리)이 없었다. 커밋이 굳으면 예전처럼 행 · 디스크가 함께
    사라지고, 이 리포트의 꾸러미 자리(`ontology/<리포트 id>/`)도 빈 폴더째 없어진다(다음 판 목록 11-15 「빈 폴더」)."""
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        rows, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)
        assert len(rows) == 1 and len(disk) == 1
        html = storage.abs_path((await db.get(SessionFile, rep.source_file_id)).rel_path)
        html.write_text("<html></html>")

        async def lost():
            raise RuntimeError("커밋 유실")
        with monkeypatch.context() as m:
            m.setattr(db, "commit", lost)
            with pytest.raises(RuntimeError, match="커밋 유실"):
                await svc.delete_report(db, rep)
        await db.rollback()
        rep = await db.get(ImpactReport, rid)
        assert rep is not None and await _package_files(db, sid, rid) == rows
        assert _disk_files(uid, sid, rid) == disk and html.is_file(), "커밋이 깨졌는데 디스크 파일을 지웠다"
        await svc.delete_report(db, rep)
        assert await _package_files(db, sid, rid) == [] and _disk_files(uid, sid, rid) == [] and not html.exists()
        assert not (storage.session_abs_dir(uid, sid) / "ontology" / rid).exists(), "지운 리포트의 꾸러미 자리(빈 폴더)가 남았다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("source", ["kept", "gone"])
async def test_a_delete_queued_behind_an_attach_removes_the_file_the_attach_lands(db, monkeypatch, source):
    """지우기는 리포트 행을 **먼저** 잠그고 그 뒤에 지울 꾸러미 파일을 읽는다 — 붙이기가 행을 쥔 채 새 꾸러미 파일(행 · 디스크)을 놓고 굳히는 사이에
    온 지우기는 그 잠금 앞에서 기다렸다가 그 새 파일까지 지운다. 그 잠금을 빼도 시험이 모두 초록이었다(검토 3차 11-14 h1). 빼면 원본 파일이
    있는 리포트(kept)는 교착한다 — 지우기는 원본 파일 행을 지우다 리포트 행을 기다리고(FK 의 SET NULL), 붙이기는 요약을 다시 쓰다 그 파일
    행을 기다린다(리포트 행의 FK 검사). 원본 파일이 없는 리포트(gone)는 아직 안 굳은 새 파일 행을 못 본 채 리포트만 지워, 주인 없는 꾸러미
    파일(행 · 디스크)이 세션에 남는다."""
    import asyncio

    from sqlalchemy import text

    from app.database import SessionLocal

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        if source == "gone":
            rep.source_file_id = None
            await db.commit()
        async with SessionLocal() as sx:
            rx = await sx.get(ImpactReport, rid)
            paused, go = _pause_in_plan(monkeypatch, sx)
            ta = asyncio.create_task(svc.attach_ontology(sx, rx, FIX.read_bytes()))
            await asyncio.wait_for(paused.wait(), 15)         # 붙이기가 행을 쥐었고 새 파일(행 · 디스크)을 놓았다 — 아직 안 굳혔다
            pid = (await db.execute(text("select pg_backend_pid()"))).scalar_one()
            td = asyncio.create_task(svc.delete_report(db, rep))
            try:
                await _waits_for_a_lock(pid)
            finally:
                go.set()
                res = await asyncio.gather(asyncio.wait_for(ta, 60), asyncio.wait_for(td, 60), return_exceptions=True)
        assert not any(isinstance(x, BaseException) for x in res), res
        assert res[0]["already"] is False and await _count(db, ImpactReport, ImpactReport.id == rid) == 0
        assert await _package_files(db, sid, rid) == [] and _disk_files(uid, sid, rid) == [], \
            "지운 리포트의 꾸러미 파일(행 · 디스크)이 남았다"
    finally:
        await _drop(db, u)


def _pause_after_lock(monkeypatch, who):
    """`who` 세션이 리포트 행 잠금(`bridges.lock_report`)을 쥔 직후 멈춘다 — 붙이기 · 리포트 지우기가 쓰기 전에 다른 길을 끼워 넣는다."""
    import asyncio
    paused, go = asyncio.Event(), asyncio.Event()
    orig = br.lock_report

    async def hook(dbx, rid):
        await orig(dbx, rid)
        if dbx is who and not go.is_set():
            paused.set()
            await go.wait()
    monkeypatch.setattr(br, "lock_report", hook)
    return paused, go


@ON_SESSION_LOOP
async def test_a_report_delete_and_a_delete_of_its_source_file_take_the_same_lock_order(db, monkeypatch):
    """리포트 지우기는 리포트 행 → 그 파일 행 차례로 잠근다. 파일 지우기(그 리포트의 원본 HTML)는 예전엔 파일 행을 먼저 지우고 FK(SET NULL)로
    리포트 행에 가 거꾸로 엇갈려 교착했다(검토 3차 11-14 SRC-08 결함 8 — main 에도 있던 것). 이제 파일 지우기도 그 파일을 가리키는 리포트
    행을 먼저 잠그고, 리포트 지우기가 굳은 뒤엔 지울 파일 행이 없어 그대로 끝난다. 둘 다 오류 없이 끝나고 리포트 · 파일 행 · 디스크 파일이
    없다."""
    import asyncio

    from sqlalchemy import text

    from app.database import SessionLocal
    from app.modules.sessions import services as sess_svc

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        html = await db.get(SessionFile, rep.source_file_id)
        hid, hpath = html.id, storage.abs_path(html.rel_path)
        hpath.parent.mkdir(parents=True, exist_ok=True)
        hpath.write_text("<html></html>")
        async with SessionLocal() as sr, SessionLocal() as sf:
            rr = await sr.get(ImpactReport, rid)
            ff = await sf.get(SessionFile, hid)
            paused, go = _pause_after_lock(monkeypatch, sr)
            tr = asyncio.create_task(svc.delete_report(sr, rr))
            await asyncio.wait_for(paused.wait(), 15)           # 리포트 지우기가 리포트 행을 쥐었다 — 아직 파일 행은 안 건드렸다
            pid = (await sf.execute(text("select pg_backend_pid()"))).scalar_one()
            tf = asyncio.create_task(sess_svc.delete_file(sf, ff))
            try:
                await _waits_for_a_lock(pid)
            finally:
                go.set()
                res = await asyncio.gather(asyncio.wait_for(tr, 60), asyncio.wait_for(tf, 60), return_exceptions=True)
        assert not any(isinstance(x, BaseException) for x in res), res
        assert await _count(db, ImpactReport, ImpactReport.id == rid) == 0
        assert await _count(db, SessionFile, SessionFile.id == hid) == 0 and not hpath.exists()
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_session_delete_behind_an_attach_leaves_no_package_file_on_disk(db, monkeypatch):
    """세션 지우기는 세션 행을 먼저 잠그고(붙이기의 세션 KEY SHARE 뒤에 선다) 행을 지워 굳힌 **뒤에** 폴더를 지운다. 예전엔 폴더부터 지우고
    세션 행 앞에서 기다렸다 — 그새 붙이기가 세션 폴더를 다시 만들어 꾸러미 파일을 쓰고 굳히면, 지우기가 연쇄로 행을 다 지운 뒤 그 파일이
    주인 없이 디스크에 남았다(검토 3차 11-14 SRC-08 결함 9 — main 에도 있던 것)."""
    import asyncio

    from sqlalchemy import text

    from app.database import SessionLocal
    from app.modules.sessions import services as sess_svc

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        async with SessionLocal() as sa, SessionLocal() as sd:
            ra = await sa.get(ImpactReport, rid)
            sess = await sd.get(Session, sid)
            paused, go = _pause_after_lock(monkeypatch, sa)
            ta = asyncio.create_task(svc.attach_ontology(sa, ra, FIX.read_bytes()))
            await asyncio.wait_for(paused.wait(), 15)           # 붙이기가 세션 행(KEY SHARE) · 리포트 행을 쥐었다 — 아직 안 썼다
            pid = (await sd.execute(text("select pg_backend_pid()"))).scalar_one()
            td = asyncio.create_task(sess_svc.delete_session(sd, sess))
            try:
                await _waits_for_a_lock(pid)
            finally:
                go.set()
                res = await asyncio.gather(asyncio.wait_for(ta, 60), asyncio.wait_for(td, 60), return_exceptions=True)
        assert not any(isinstance(x, BaseException) for x in res), res
        assert await _count(db, Session, Session.id == sid) == 0
        assert not storage.session_abs_dir(uid, sid).exists(), \
            f"지운 세션의 폴더가 남았다: {[str(p) for p in storage.session_abs_dir(uid, sid).rglob('*')]}"
    finally:
        await _drop(db, u)


# ── 꾸러미에 같은 관계가 두 번이면 검사가 거절한다(결정 11-12) ───────────────────────────────────────────

@ON_SESSION_LOOP
async def test_a_package_listing_a_relation_twice_is_a_422_and_changes_nothing(db):
    """같은 관계(이름 · 양 끝)가 두 번 든 꾸러미는 검사에서 거절한다 — 422 duplicate_relation 과 그 선. 본 쓰기의 유일 제약까지 가지
    않으니 옛 꾸러미 · 행 · 파일이 그대로다(예전에는 쓰기에서 깨져 500 이었다)."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        files, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)
        pkg = _pkg()
        pkg["_note"] = str(pkg.get("_note") or "") + " (같은 관계가 두 번인 판)"
        r0 = pkg["relations"][0]
        pkg["relations"].append(json.loads(json.dumps(r0)))
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post(f"/api/v1/reports/{rid}/cae", files={"file": ("report.ontology.json", _raw(pkg), "application/json")})
        msg = r.json().get("message") or ""
        assert r.status_code == 422 and "duplicate_relation" in msg, r.text[:400]
        assert f"{r0['relation']} {r0['src'][0]} {r0['src'][1]} → {r0['dst'][0]} {r0['dst'][1]}" in msg, msg
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert (stored["sha256"], stored["file_id"]) == (first["sha256"], first["file_id"])
        assert await _package_files(db, sid, rid) == files and _disk_files(uid, sid, rid) == disk
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_422_that_names_package_keys_is_one_bounded_printable_line(db):
    """422 본문은 꾸러미가 준 key 가 어떻든 찍히는 글자 한 줄 · 상한 안이다 — 겹친 관계의 까닭은 key 를 날것으로 실어 NUL · 줄바꿈 · 짝 없는
    대리 문자가 응답에 그대로 나갔고, 2만 자 key 는 2만 자 본문이 됐다(검토 3차 11-14 결함 6b). 무슨 글자였는지는 풀어 쓴 꼴로 남는다."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    rid = rep.id
    try:
        pkg = _pkg()
        part = next(o for o in pkg["objects"] if o["type"] == "cae_part")
        side = next(r for r in pkg["relations"] if r["relation"] == "contact_side")
        odd = "part/\x00줄\n바꿈\udcff/" + "k" * 20000
        pkg["objects"].append({**part, "key": odd})
        pkg["relations"] += [{**side, "dst": ["cae_part", odd]}, {**side, "dst": ["cae_part", odd]}]
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post(f"/api/v1/reports/{rid}/cae",
                             files={"file": ("report.ontology.json", json.dumps(pkg).encode(), "application/json")})
        msg = r.json().get("message") or ""
        assert r.status_code == 422 and "duplicate_relation" in msg, r.text[:400]
        assert msg.isprintable() and len(msg) <= op.WHY_LIMIT + 40, (len(msg), msg[:300])
        assert "part/\\x00줄\\n바꿈\\udcff/kkk" in msg and msg.endswith("한 번만 싣습니다"), msg[:300]
        assert (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one() is None
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("bad", ["\x00", "\ud800"], ids=["NUL", "lone_surrogate"])
async def test_a_package_carrying_a_character_postgres_cannot_store_is_a_422_and_changes_nothing(db, bad):
    """0.6 고장 종류의 모양 규칙은 NUL · 짝 없는 대리 문자를 지나보냈고, 다른 글 칸(제목 · 이름)은 원래 규칙이 없었다 — 검사를 지나 본 쓰기에서
    깨져 500 이었다(검토 rv_beta2 — 22P05 · 22P02). 이제 검사가 422 로 거절하고 아무것도 바꾸지 않는다 — 앞서 실은 꾸러미 · 행 · 파일 그대로."""
    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user

    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        files, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        for field in ("failure_mode", "title"):
            pkg = _pkg()
            pkg["vocabulary"].update(version="0.6", sha256=next(s for s, n in op.ACCEPTED.items() if n == op.CANONICAL))
            finding = next(o for o in pkg["objects"] if o["type"] == "cae_finding")
            finding["properties"][field] = f"cr{bad}ack"
            async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
                r = await c.post(f"/api/v1/reports/{rid}/cae",
                                 files={"file": ("report.ontology.json", json.dumps(pkg).encode(), "application/json")})
            msg = r.json().get("message") or ""
            assert r.status_code == 422 and "저장할 수 없는 글자" in msg and f"properties.{field}" in msg, (field, r.status_code, r.text[:400])
            stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
            assert (stored["sha256"], stored["file_id"]) == (first["sha256"], first["file_id"]), field
            assert await _package_files(db, sid, rid) == files and _disk_files(uid, sid, rid) == disk, field
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("kind", ["finding", "part"])
async def test_human_lines_keep_each_side_when_the_taker_row_arrives_first_in_one_receipt(db, mirror, kind):
    """A → B 뒤 X → A 를 **한 받기**에 [A(옛 X), B(옛 A)] 차례로 받아도 A 의 사람 선은 B 로, X 의 사람 선은 A 로 간다(13절 「같은 규칙으로」 ·
    사용자 결정 12-05 D1 — 층 1 이 A → B 를 먼저 맞추고 짝도 먼저 적는다). `finding` 은 한 소견이 두 끝을 가진 다대다(예전엔 접혀 선 하나와
    메모를 잃었다), `part` 는 서로 다른 파트의 다대일(적대 검토 RVQ1 b1)."""
    t = ulid.new().str.lower()
    a, b, x = f"cbt:tk-a-{t}", f"cbt:tk-b-{t}", f"cbt:tk-x-{t}"
    dst = "failure_mode" if kind == "finding" else "part"
    sa, sx = ("finding/7", "finding/7") if kind == "finding" else ("part/5", "part/6")
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, dst, {"key": a}, {"key": x})
        assert (await br.confirm(db, rep, src_key=sx, dst_key=x, by="o", note="X 의 선"))["ok"]
        assert (await br.confirm(db, rep, src_key=sa, dst_key=a, by="o", note="A 의 선"))["ok"]
        await _core(db, dst, {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"},
                    {"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T4"})
        got = await onto_svc.reflect_after_sync(db)
        human = {(k, d): (e.properties or {}).get("note") for (k, d), e in (await _lines(db, rep.id)).items()
                 if (e.properties or {}).get("basis") == "human"}
        assert human == {(sa, b): "A 의 선", (sx, a): "X 의 선"}, (human, got.get("bridge_ends_error"))
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
async def test_a_human_line_on_a_reused_name_stays_when_everything_is_received_again(db, mirror):
    """A → B · X → A 를 받고 반영한 뒤 허브가 X 를 다시 쓰고 사람이 재사용 X 로 선을 확정한다. 처음부터 받기가 [B(옛 A) · A(옛 X) · X] 를 다시
    보내도(달라진 것 없음) 그 선은 X 에 남는다 — 층 1 이 이미 받은 사실로 짝을 다시 세지 않는다(사용자 결정 12-05 D1 · 적대 검토 RVQ1 b3)."""
    t = ulid.new().str.lower()
    a, b, x = f"cbt:tk-a-{t}", f"cbt:tk-b-{t}", f"cbt:tk-x-{t}"
    u, rep = await _make(db)
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a}, {"key": x})
        await _core(db, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _core(db, "part", {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"})
        await onto_svc.reflect_after_sync(db)
        await _core(db, "part", {"key": x, "label": "다시 쓴 X", "updated_at": "T4"})
        assert (await br.confirm(db, rep, src_key="part/6", dst_key=x, by="o", note="다시 쓴 X 의 선"))["ok"]
        await onto_svc.reflect_after_sync(db)
        await _core(db, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"},
                    {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"},
                    {"key": x, "label": "다시 쓴 X", "updated_at": "T4"})
        await onto_svc.reflect_after_sync(db)
        assert [d for (k, d) in await _lines(db, rep.id) if k == "part/6"] == [x], "다시 받은 전량에 다시 쓴 X 의 사람 선이 옮겨졌다"
    finally:
        await _drop(db, u)


@ON_SESSION_LOOP
@pytest.mark.parametrize("when", ["before", "window"])
async def test_a_human_line_confirmed_while_the_receive_is_open_follows_the_rename(db, mirror, when):
    """코어 part A → B. 받기(세션 s1)가 짝을 찍고 아직 굳기 전에 사람이(세션 s2) A 로 선을 확정 · 굳힌다 — 그 눈에는 A 가 살아 있다. 다시
    쓴 A 가 없으니 그 선은 B 로 간다(13절 「같은 규칙으로」 + 읽기 ⓑ). 받기가 굳기 바로 앞에 짝의 처음 받은 때를 다시 찍어 다음 반영이
    옮긴다(적대 검토 RVQ3 · 권고 (가)). 예전엔 그 선이 영영 A 에 남고 보기가 「다음 받기가 옮긴다」 를 보였다."""
    import asyncio

    from app.database import SessionLocal
    t = ulid.new().str.lower()
    a, b = f"cbt:rw-a-{t}", f"cbt:rw-b-{t}"
    u, rep = await _make(db)
    rid = rep.id
    s1, s2 = SessionLocal(), SessionLocal()
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a})
        await db.commit()

        async def confirm():
            got = await br.confirm(s2, await s2.get(ImpactReport, rid), src_key="part/5", dst_key=a, by="o", note="창에서 확정")
            assert got["ok"], got

        if when == "before":
            await confirm()
            await s2.commit()
        await _core(s1, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        if when == "window":
            await asyncio.wait_for(confirm(), 8)
            await asyncio.wait_for(s2.commit(), 8)
        await onto_svc.reflect_after_sync(s1)
        await s1.commit()
        for n in (2, 3):
            async with SessionLocal() as s:
                await _core(s, "part", {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": f"T{n + 1}"})
                await onto_svc.reflect_after_sync(s)
                await s.commit()
        async with SessionLocal() as s:
            assert [d for (k, d) in await _lines(s, rid) if k == "part/5"] == [b], when
    finally:
        for s in (s1, s2):
            await s.rollback()
            await s.close()
        await _drop(db, u)
        async with SessionLocal() as s:
            await s.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.in_([a, b])))
            await s.execute(delete(OntoObject).where(OntoObject.key.in_([a, b]), OntoObject.report_id.is_(None)))
            await s.commit()


@ON_SESSION_LOOP
@pytest.mark.parametrize("after", ["nothing", "another_call"])
async def test_a_human_line_on_a_taker_of_the_old_name_is_not_dragged_by_the_next_receive(db, mirror, monkeypatch, own_sync_lock,
                                                                                          after):
    """코어 part 한 쪽에 [B(옛 A) · A(옛 X)] — A 로 확정한 사람 선은 B 로, X 로 확정한 선은 A 로 간다(사용자 결정 12-05 D1 · 13절 「같은
    규칙으로」). 반영은 받은 것이 굳은 뒤에 돈다 — 예전엔 그 쪽 뒤에 허브를 더 부르지 않으면 받기 · 반영 · 굳기가 한 트랜잭션이라 굳기 앞
    다시 찍기가 짝 A → B 를 반영 뒤로 늦춰, 다음 받기의 반영이 X 의 선을 B 로 끌고 갔다(적대 검토 Z1 — 판 · 별칭은 test_sp_layer2 의 같은
    꼴). `another_call` 은 대조(허브를 한 번 더 불러 그 앞에서 굳힌다)."""
    from test_sp_layer2 import _pages_as_sync_all, _QuietHub, _sync_on

    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = ulid.new().str.lower()
    a, b, x = f"cbt:zd-a-{t}", f"cbt:zd-b-{t}", f"cbt:zd-x-{t}"
    u, rep = await _make(db)
    rid = rep.id
    runs: list[int] = []
    try:
        await svc.attach_ontology(db, rep, FIX.read_bytes())
        await _core(db, "part", {"key": a}, {"key": x})
        await db.commit()
        assert (await br.confirm(db, rep, src_key="part/6", dst_key=x, by="o", note="X 의 선"))["ok"]
        await db.commit()
        assert (await br.confirm(db, rep, src_key="part/5", dst_key=a, by="o", note="A 의 선"))["ok"]
        await db.commit()
        pages = [[{"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T2"},
                  {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"}]]
        monkeypatch.setattr(plm_sync, "sync_all", _pages_as_sync_all("part", pages, call_after=after == "another_call"))
        for n in (1, 2, 3):                   # 이름 바뀜을 받는 받기 · 그 뒤 빈 받기 둘
            got = await plm_sync.sync_once(client=_QuietHub())
            runs.append(got.get("run_id"))
            assert got["result"] == "ok", (n, got)
            async with SessionLocal() as s:
                lines = await _lines(s, rid)
                assert ([d for (k, d) in lines if k == "part/5"], [d for (k, d) in lines if k == "part/6"]) == ([b], [a]), \
                    (n, "X 의 사람 선이 원래 A 의 이름 바뀜을 따라 B 로 끌려갔다")
    finally:
        await _drop(db, u)
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.in_([a, b, x])))
            await s.execute(delete(OntoObject).where(OntoObject.key.in_([a, b, x]), OntoObject.report_id.is_(None)))
            await s.commit()


@ON_SESSION_LOOP
@pytest.mark.parametrize("where", ["create", "mkdir"])
async def test_an_attach_whose_package_place_cannot_be_made_is_an_attach_error_and_changes_nothing(db, monkeypatch, where):
    """꾸러미 자리를 만들지 못하면(디스크가 찼다 · 폴더를 못 만든다) 싣는 쓰기가 깨진 것이다 — OntoAttachError(REST 500 「싣지 못했습니다 — …
    아무것도 바꾸지 않았습니다」)이고 옛 꾸러미 · 행은 그대로다. 자리를 O_EXCL 로 잡게 된 뒤(becdfda3) 그 줄이 try 밖에 있어 날 OSError 가
    올라가 「서버 내부 오류」 500 이 났다(적대 검토 RVQ6)."""
    import errno
    import os

    import httpx
    from httpx import ASGITransport

    from app.main import create_app
    from app.shared.auth import get_current_user
    u, rep = await _make(db)
    uid, rid, sid = u.id, rep.id, rep.session_id
    try:
        first = await svc.attach_ontology(db, rep, FIX.read_bytes())
        files, disk = await _package_files(db, sid, rid), _disk_files(uid, sid, rid)
        raw = _variant("자리를 못 만드는 판")
        if where == "create":
            real_open = os.open

            def no_room(path, flags, *a, **k):
                if sid in os.fspath(path) and flags & os.O_EXCL:
                    raise OSError(errno.ENOSPC, "No space left on device", os.fspath(path))
                return real_open(path, flags, *a, **k)
            monkeypatch.setattr(os, "open", no_room)
        else:
            real_mkdir = Path.mkdir

            def no_mkdir(self, *a, **k):
                if sid in str(self) and "ontology" in str(self) and not self.exists():
                    raise PermissionError(errno.EACCES, "Permission denied", str(self))
                return real_mkdir(self, *a, **k)
            monkeypatch.setattr(Path, "mkdir", no_mkdir)
        with pytest.raises(svc.OntoAttachError) as err:
            await svc.attach_ontology(db, rep, raw)
        assert not err.value.unknown and ("OSError" in str(err.value) or "PermissionError" in str(err.value)), str(err.value)
        assert not _columns_expired(rep) and rep.ontology["sha256"] == first["sha256"], "되감은 뒤 리포트 객체를 다시 읽어 둔다"
        await db.refresh(u)
        app = create_app()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
            r = await c.post(f"/api/v1/reports/{rid}/cae", files={"file": ("report.ontology.json", raw, "application/json")})
        assert r.status_code == 500 and "아무것도 바꾸지 않았습니다" in r.json()["message"], (r.status_code, r.text[:300])
        monkeypatch.undo()
        stored = (await db.execute(select(ImpactReport.ontology).where(ImpactReport.id == rid))).scalar_one()
        assert stored["sha256"] == first["sha256"] and await _package_files(db, sid, rid) == files
        assert _disk_files(uid, sid, rid) == disk
    finally:
        monkeypatch.undo()
        await _drop(db, u)
