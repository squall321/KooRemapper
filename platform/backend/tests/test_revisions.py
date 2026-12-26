"""개정 잇기 — **기계는 후보를 내고 사람이 확정한다.**

여기서 지키는 것 셋.
① **순환을 막는다** — 안 막으면 개정 줄을 따라가는 질의가 영원히 돈다.
② ★**사람의 확정을 기계가 덮지 않는다** — 자동 경로가 다시 지나가며 `rev_source` 를
   되돌리면 사람이 고친 사실이 사라진다. 재인제스트는 리포트를 **새로 만들기** 때문에
   이 경로를 반드시 다시 지나간다.
③ **어긋남을 조용히 맞추지 않는다** — 맞추면 사람이 넣은 값과 저장된 값이 달라지고 그
   차이는 아무 데도 안 뜬다.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import delete, select

from app.models import SOURCE_HUB, ImpactReport, OntoObject, OntoRelation
from app.modules.ontology import services as onto

pytestmark = pytest.mark.asyncio(loop_scope="session")


@pytest.fixture()
def task():
    """시험마다 고유한 과제코드 — 개발 DB 를 공유하므로 서로를 밟지 않는다."""
    return f"PRJ-{ulid.new().str[:10]}"


def _report(*, project="", code="", embed="", rid=None):
    em = {}
    if project:
        em["project"] = project
    if code:
        em["dev_revision"] = {"code": code}
    return ImpactReport(id=rid or ulid.new().str, session_id="s", user_id=1,
                        kind="sphere", project_name=embed, eng_meta=em or None, n_cases=0)


async def _clean(db, task):
    like = f"{task}@%"
    await db.execute(delete(OntoRelation).where(OntoRelation.dst_key.like(like)))
    await db.execute(delete(OntoRelation).where(OntoRelation.src_key.like(like)))
    await db.execute(delete(OntoObject).where(OntoObject.key.like(like)))
    await db.execute(delete(OntoObject).where(OntoObject.key == task))
    await db.commit()


async def _edges(db, relation, **where):
    stmt = select(OntoRelation).where(OntoRelation.relation == relation,
                                      OntoRelation.deleted.is_(False))
    for k, v in where.items():
        stmt = stmt.where(getattr(OntoRelation, k) == v)
    return (await db.execute(stmt)).scalars().all()


# ── 순서는 데이터다 ────────────────────────────────────────────────────────

async def test_the_sequence_puts_the_phases_in_order():
    """`r`(재차수)을 그 단계 **끝**에 두는 것은 우리가 고른 약속이다 — 그래서 데이터로 둔다."""
    order = ["pre", "dv1", "dv2", "dv3", "dvr", "pv1", "pv2", "pv3", "pvr", "pra", "mp"]
    seqs = []
    for code in order:
        rev = onto.parse_stage(code)
        seqs.append(onto.rev_seq(rev["phase"], rev.get("round")))
    assert seqs == sorted(seqs), list(zip(order, seqs))
    assert len(set(seqs)) == len(seqs), "두 판이 같은 순서를 갖는다"


# ── 확정 ───────────────────────────────────────────────────────────────────

async def test_set_revision_makes_the_object_and_three_edges(db, task):
    rep = _report()
    try:
        got = await onto.set_revision(db, rep, task_key=task, code="dv1",
                                      decided_by="koo.park")
        await db.commit()
        assert got["ok"], got
        assert got["key"] == f"{task}@dv1"
        obj = (await db.execute(select(OntoObject).where(
            OntoObject.key == got["key"]))).scalar_one()
        p = obj.properties
        assert (p["code"], p["phase"], p["round"]) == ("dv1", "dv", "1")
        assert p["rev_seq"] == onto.rev_seq("dv", "1")
        assert p["rev_source"] == "manual" and p["decided_by"] == "koo.park"
        assert obj.source == "dynaforge", "자체 객체여야 한다"
        assert len(await _edges(db, onto.REL_OF, src_key=got["key"])) == 1
        measured = await _edges(db, onto.REL_MEASURED, dst_key=got["key"])
        assert [e.src_key for e in measured] == [rep.id]
        assert measured[0].src_type == "impact_report", "리포트는 선의 끝점으로만 산다"
        # 리포트를 `onto_objects` 에 복제하지 않았다
        made = (await db.execute(select(OntoObject).where(
            OntoObject.type_slug == "impact_report"))).scalars().all()
        assert made == []
    finally:
        await _clean(db, task)


async def test_reconfirming_moves_the_report_instead_of_adding_a_second_link(db, task):
    """리포트 하나에 개정 하나(앞 계획 §7 ③). 다시 확정하면 옛 판에서 **빠진다** — 안 빠지면 같은 리포트가 두 판의
    최악값에 다 들어가 판끼리 견준 숫자가 틀어진다(10-30 실측으로 잡혔다). 옛 개정 객체는 남는다(unlink 와 같다)."""
    rep = _report(project=task, code="dv1")
    try:
        await onto.set_revision(db, rep, task_key=task, code="dv1", source="manual")
        await onto.set_revision(db, rep, task_key=task, code="pv1", source="manual")
        linked = await _edges(db, onto.REL_MEASURED, src_key=rep.id)
        assert [e.dst_key for e in linked] == [f"{task}@pv1"], [e.dst_key for e in linked]
        line = {x["code"]: x["reports"] for x in await onto.history(db, task)}
        assert line == {"dv1": [], "pv1": [rep.id]}, line
    finally:
        await _clean(db, task)


async def _owned_report(db, task: str, code: str):
    """DB 에 실제로 있는 리포트(사용자 · 세션 포함) — 트리거는 실제 행이 지워질 때만 돈다. 한 트랜잭션 안이라 끝에 되돌린다."""
    from app.models import Session, User
    from app.shared import security
    u = User(email=f"rev_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.flush()
    s = Session(id=ulid.new().str, user_id=u.id, name="rev-trigger", storage_path="x")
    db.add(s)
    await db.flush()
    rep = ImpactReport(id=ulid.new().str, session_id=s.id, user_id=u.id, kind="sphere",
                       eng_meta={"project": task, "dev_revision": {"code": code}}, n_cases=0)
    db.add(rep)
    await db.flush()
    await onto.set_revision(db, rep, task_key=task, code=code, source="manual")
    return u, s, rep


async def test_deleting_a_report_takes_its_revision_link_with_it(db, task):
    """사용자 결정 10-30 — 리포트를 지우면 그 개정 선도 지운다. 선의 끝점은 key 라 FK 가 없어 DB 트리거(0019)가 맡는다.
    남으면 개정 비교의 리포트 수에 없는 리포트가 들어간다(dev 에 411개가 그렇게 남아 있었다)."""
    from sqlalchemy import delete as sql_delete

    from app.models import Session
    try:
        _, _, gone = await _owned_report(db, task, "dv1")
        _, s2, kept = await _owned_report(db, task, "dv1")
        assert len(await _edges(db, onto.REL_MEASURED, dst_key=f"{task}@dv1")) == 2
        await db.delete(gone)                       # API 의 delete_report 와 같은 꼴
        await db.flush()
        assert [e.src_key for e in await _edges(db, onto.REL_MEASURED, dst_key=f"{task}@dv1")] == [kept.id], \
            "지운 리포트의 선이 남았거나 남의 선까지 지웠다"
        await db.execute(sql_delete(Session).where(Session.id == s2.id))   # 세션 삭제 — 리포트는 FK 연쇄로 지워진다
        assert await _edges(db, onto.REL_MEASURED, dst_key=f"{task}@dv1") == [], "연쇄로 지워진 리포트의 선이 남았다"
        assert (await onto.history(db, task))[0]["reports"] == []
    finally:
        await db.rollback()


async def test_a_bad_code_is_refused(db, task):
    rep = _report()
    for bad in ("dv", "pv", "mp2", "zz", ""):
        got = await onto.set_revision(db, rep, task_key=task, code=bad)
        assert got["ok"] is False, bad


async def test_a_missing_task_mirror_does_not_block_but_says_so(db, task):
    """허브가 아직 없다 — 막으면 개정을 아예 못 붙인다. 대신 **확인 못 했다**고 말한다."""
    rep = _report()
    try:
        got = await onto.set_revision(db, rep, task_key=task, code="pre")
        await db.commit()
        assert got["ok"] and got["task_unverified"] is True
        assert "확인" in got["detail"]
    finally:
        await _clean(db, task)


async def test_a_present_task_mirror_is_verified(db, task):
    rep = _report()
    try:
        db.add(OntoObject(type_slug="plm_task", key=task, label="과제",
                          source=SOURCE_HUB, properties={}))
        await db.flush()
        got = await onto.set_revision(db, rep, task_key=task, code="pre")
        await db.commit()
        assert got["ok"] and got["task_unverified"] is False
    finally:
        await _clean(db, task)


# ── ① 순환 ────────────────────────────────────────────────────────────────

async def test_a_self_supersede_is_refused(db, task):
    rep = _report()
    try:
        got = await onto.set_revision(db, rep, task_key=task, code="dv1",
                                      supersedes=f"{task}@dv1")
        assert got["ok"] is False and got["error"] == "self_supersede"
    finally:
        await _clean(db, task)


async def test_a_cycle_in_the_chain_is_refused(db, task):
    """★안 막으면 개정 줄을 따라가는 질의가 **영원히 돈다.**"""
    try:
        await onto.set_revision(db, _report(), task_key=task, code="pre")
        await onto.set_revision(db, _report(), task_key=task, code="dv1",
                                supersedes=f"{task}@pre")
        await db.commit()
        # pre 가 dv1 을 앞 판으로 삼으면 pre → dv1 → pre 가 된다
        got = await onto.set_revision(db, _report(), task_key=task, code="pre",
                                      supersedes=f"{task}@dv1")
        assert got["ok"] is False and got["error"] == "cycle"
    finally:
        await _clean(db, task)


async def test_a_cycle_through_an_older_previous_line_is_refused_too(db, task):
    """한 판에 앞 판 선이 둘일 수 있다 — 앞 판을 바꿔 다시 확정하면 옛 선이 남는다(그 뿌리는 결정 거리). 순환 검사는 개정 줄이 보이는 선
    하나(나중 선)만 따라가 옛 선을 거쳐 도는 줄을 놓쳤다 — dv3 → {dv1(옛) · dv2(나중)} 일 때 dv1 이 dv3 를 앞 판으로 삼으면 dv1 → dv3 →
    dv1 이 굳었다(다음 판 목록 11-15). 이제 살아 있는 앞 판 선을 모두 따라간다."""
    try:
        for code in ("dv1", "dv2"):
            await onto.set_revision(db, _report(), task_key=task, code=code)
        await onto.set_revision(db, _report(), task_key=task, code="dv3", supersedes=f"{task}@dv1")
        # 12-03 전 데이터 — 다시 확정이 옛 선을 걷지 않던 때의 둘째 선(dv3 → dv2)을 손으로 둔다(이제 다시 확정은 옛 선을 걷는다)
        db.add(OntoRelation(relation=onto.REL_SUPERSEDES, src_type=onto.TYPE_REVISION, src_key=f"{task}@dv3",
                            dst_type=onto.TYPE_REVISION, dst_key=f"{task}@dv2", source="dynaforge", deleted=False))
        await db.flush()
        assert sorted(e.dst_key for e in await _edges(db, onto.REL_SUPERSEDES, src_key=f"{task}@dv3")) == \
            [f"{task}@dv1", f"{task}@dv2"], "이 시험은 앞 판 선이 둘인 판을 만든다"
        got = await onto.set_revision(db, _report(), task_key=task, code="dv1", supersedes=f"{task}@dv3")
        assert got["ok"] is False and got["error"] == "cycle", got
    finally:
        await _clean(db, task)


async def test_a_manual_reconfirm_retires_the_other_previous_lines_of_the_revision(db, task):
    """사용자 결정 12-03 — 사람이 앞 판을 바꿔 다시 확정하면 그 판의 다른 살아 있는 앞 판 선을 걷는다(`deleted` — 정의가 many_to_one 이다).
    예전엔 옛 선이 남아 한 판에 앞 판 선이 둘이 됐고, 처음 앞 판으로 되돌려 다시 확정해도 개정 줄은 나중 선을 보여 바뀐 것이 없었다. 앞 판
    없이 다시 확정하거나 기계 길로 잇는 것은 앞 판 선을 건드리지 않는다."""
    try:
        for code in ("dv1", "dv2"):
            await onto.set_revision(db, _report(), task_key=task, code=code)
        r3 = _report()
        assert (await onto.set_revision(db, r3, task_key=task, code="dv3", supersedes=f"{task}@dv1"))["ok"]
        assert (await onto.set_revision(db, r3, task_key=task, code="dv3", supersedes=f"{task}@dv2"))["ok"]
        live = await _edges(db, onto.REL_SUPERSEDES, src_key=f"{task}@dv3")
        assert [e.dst_key for e in live] == [f"{task}@dv2"], "옛 앞 판 선이 남았다"
        assert (await onto.set_revision(db, r3, task_key=task, code="dv3", supersedes=f"{task}@dv1"))["ok"]
        assert [e.dst_key for e in await _edges(db, onto.REL_SUPERSEDES, src_key=f"{task}@dv3")] == [f"{task}@dv1"]
        assert {x["code"]: x for x in await onto.history(db, task)}["dv3"]["supersedes"] == f"{task}@dv1", \
            "처음 앞 판으로 되돌린 다시 확정이 개정 줄에 보이지 않는다"
        assert (await onto.set_revision(db, _report(), task_key=task, code="dv3"))["ok"]           # 앞 판 없이 — 그대로
        assert (await onto.set_revision(db, _report(project=task, code="dv3"), task_key=task, code="dv3",
                                        source="eng_meta"))["ok"]                                # 기계 길 — 그대로
        assert [e.dst_key for e in await _edges(db, onto.REL_SUPERSEDES, src_key=f"{task}@dv3")] == [f"{task}@dv1"]
    finally:
        await _clean(db, task)


# ── ② 사람의 확정을 기계가 덮지 않는다 ────────────────────────────────────

async def test_a_manual_decision_survives_a_later_automatic_pass(db, task):
    """★**이 시험이 S3 의 이유다.** 재인제스트는 리포트를 새로 만들므로 자동 경로를 반드시
    다시 지나간다. 그때 `rev_source` 가 `eng_meta` 로 되돌아가면 사람이 고친 사실이 사라진다."""
    try:
        first = _report()
        await onto.set_revision(db, first, task_key=task, code="dv1",
                                decided_by="koo.park", note="사람이 확인함")
        await db.commit()
        # 재인제스트 — **새 리포트 행**이 같은 eng_meta 로 자동 경로를 지나간다
        again = _report(project=task, code="dv1")
        got = await onto.link_from_eng_meta(db, again)
        await db.commit()
        assert got["ok"], got
        obj = (await db.execute(select(OntoObject).where(
            OntoObject.key == f"{task}@dv1"))).scalar_one()
        p = obj.properties
        assert p["rev_source"] == "manual", "사람의 확정이 지워졌다"
        assert p["decided_by"] == "koo.park" and p["note"] == "사람이 확인함"
        # 새 리포트도 같은 개정에 이어진다(개정 객체는 하나다)
        measured = await _edges(db, onto.REL_MEASURED, dst_key=f"{task}@dv1")
        assert sorted(e.src_key for e in measured) == sorted([first.id, again.id])
        assert len((await db.execute(select(OntoObject).where(
            OntoObject.key == f"{task}@dv1"))).scalars().all()) == 1
    finally:
        await _clean(db, task)


async def test_an_automatic_link_can_be_overwritten_by_a_person(db, task):
    """반대 방향은 열려 있어야 한다 — 기계가 붙인 것을 사람이 고친다."""
    try:
        rep = _report(project=task, code="dv1")
        await onto.link_from_eng_meta(db, rep)
        await db.commit()
        obj = (await db.execute(select(OntoObject).where(
            OntoObject.key == f"{task}@dv1"))).scalar_one()
        assert obj.properties["rev_source"] == "eng_meta"
        await onto.set_revision(db, rep, task_key=task, code="dv1", decided_by="koo.park")
        await db.commit()
        await db.refresh(obj)
        assert obj.properties["rev_source"] == "manual"
    finally:
        await _clean(db, task)


async def test_nothing_to_link_is_an_explicit_failure(db, task):
    got = await onto.link_from_eng_meta(db, _report())
    assert got["ok"] is False and got["error"] == "nothing_to_link"


# ── ③ 어긋남 ─────────────────────────────────────────────────────────────

async def test_a_matching_link_reports_no_mismatch(db, task):
    try:
        rep = _report(project=task, code="dv1")
        await onto.link_from_eng_meta(db, rep)
        await db.commit()
        assert await onto.mismatch(db, rep) is None
    finally:
        await _clean(db, task)


async def test_a_differing_link_is_shown_not_silently_fixed(db, task):
    """★관계가 정본이지만 **조용히 맞추지 않는다.**"""
    try:
        rep = _report(project=task, code="dv1")
        await onto.set_revision(db, rep, task_key=task, code="pv2", decided_by="koo.park")
        await db.commit()
        said = await onto.mismatch(db, rep)
        assert said and said["kind"] == "differs"
        assert said["linked"] == f"{task}@pv2" and said["eng_meta"] == f"{task}@dv1"
        # eng_meta 는 **그대로** 남아 있다(DataHub 등재·필터가 쓴다)
        assert rep.eng_meta["dev_revision"]["code"] == "dv1"
    finally:
        await _clean(db, task)


async def test_a_link_without_eng_meta_is_also_said(db, task):
    try:
        rep = _report()
        await onto.set_revision(db, rep, task_key=task, code="dv1")
        await db.commit()
        said = await onto.mismatch(db, rep)
        assert said and said["kind"] == "eng_meta_missing"
    finally:
        await _clean(db, task)


async def test_a_report_linked_by_its_embedded_task_name_is_not_a_mismatch(db, task):
    """수동 메타에 과제명이 없고 리포트에 박힌 이름(`project_name`)으로 이어진 리포트 — 잇는 쪽이 쓰는 그 이름(`report_free_task`)으로 견준다.
    예전엔 수동 메타만 읽어 「이어진 개정은 있는데 수동 메타가 비었다」(eng_meta_missing)고 말했다(기계 잇기 둘 P5 — main 에도 있던 것).
    박힌 이름과 다른 판에 이어져 있으면 그대로 「다르다」 다."""
    try:
        rep = _report(code="dv1", embed=task)
        got = await onto.link_from_eng_meta(db, rep)
        assert got["ok"] and got["key"] == f"{task}@dv1", got
        await db.commit()
        assert await onto.mismatch(db, rep) is None
        other = _report(code="dv1", embed=task)
        await onto.set_revision(db, other, task_key=task, code="dv2")
        said = await onto.mismatch(db, other)
        assert said and said["kind"] == "differs" and said["eng_meta"] == f"{task}@dv1", said
    finally:
        await _clean(db, task)


async def test_no_link_at_all_is_not_a_mismatch(db, task):
    assert await onto.mismatch(db, _report(project=task, code="dv1")) is None


# ── 후보 ───────────────────────────────────────────────────────────────────

async def test_the_eng_meta_code_is_the_strongest_candidate(db, task):
    got = await onto.candidates(db, _report(project=task, code="dv2"))
    assert got[0]["source"] == "eng_meta" and got[0]["code"] == "dv2"
    assert got[0]["valid"] is True and got[0]["rev_seq"] == onto.rev_seq("dv", "2")


async def test_an_embedded_name_offers_its_tail(db, task):
    got = await onto.candidates(db, _report(embed="감마_pv1"))
    codes = {c["code"] for c in got}
    assert "pv1" in codes
    assert any(c["source"] == "report_embed" for c in got)


async def test_a_candidate_that_is_not_a_valid_code_is_shown_not_dropped(db, task):
    """버리면 사람이 **고칠 기회**를 잃는다 — 보여 주고 왜 안 되는지 말한다."""
    got = await onto.candidates(db, _report(embed="감마_C2"))
    bad = [c for c in got if c["code"] == "c2"]
    assert bad and bad[0]["valid"] is False and bad[0]["why"]


async def test_nothing_is_invented_when_there_is_no_evidence(db, task):
    """없는 후보를 만들어 내면 사람이 그것을 고를 수 있게 된다."""
    assert await onto.candidates(db, _report()) == []


async def test_the_hub_model_revision_is_offered_when_the_task_is_known(db, task):
    try:
        db.add(OntoObject(type_slug="plm_model", key="SM-G999", label="모델",
                          source=SOURCE_HUB,
                          properties={"task": task, "model_revision": "dv3",
                                      "model_revision_kind": "차수"}))
        await db.flush()
        got = await onto.candidates(db, _report(), task_key=task)
        hub = [c for c in got if c["source"] == "hub_model_revision"]
        assert hub and hub[0]["code"] == "dv3"
        assert "SM-G999" in hub[0]["evidence"] and "차수" in hub[0]["evidence"]
    finally:
        await db.execute(delete(OntoObject).where(OntoObject.key == "SM-G999"))
        await _clean(db, task)


# ── 개정 줄 ────────────────────────────────────────────────────────────────

async def test_the_history_is_ordered_and_carries_the_reports(db, task):
    try:
        r0, r1, r2 = _report(), _report(), _report()
        await onto.set_revision(db, r0, task_key=task, code="pre")
        await onto.set_revision(db, r1, task_key=task, code="dv1",
                                supersedes=f"{task}@pre")
        await onto.set_revision(db, r2, task_key=task, code="dv1")   # 같은 판에 둘째 리포트
        await onto.set_revision(db, _report(), task_key=task, code="mp",
                                supersedes=f"{task}@dv1")
        await db.commit()
        line = await onto.history(db, task)
        assert [x["code"] for x in line] == ["pre", "dv1", "mp"]
        assert [x["rev_seq"] for x in line] == sorted(x["rev_seq"] for x in line)
        dv1 = [x for x in line if x["code"] == "dv1"][0]
        assert sorted(dv1["reports"]) == sorted([r1.id, r2.id])
        assert dv1["supersedes"] == f"{task}@pre"
        assert line[0]["supersedes"] is None
    finally:
        await _clean(db, task)


async def test_a_cad_revision_line_under_the_same_key_does_not_enter_our_history(db, task):
    """`revision_of` · `supersedes` 는 StepForge 와 같은 정의다(D11 — 출발 · 도착에 cad_revision · dev_revision) — 허브에서 받은 CAD 개정의
    선이 같은 관계 이름 · 같은 출발 key 로 와도 개발 개정 줄은 제 타입(dev_revision)의 선만 읽는다. 예전에는 key 만 보아 나중 선(id 가
    큰 것)을 앞 판으로 보였다."""
    try:
        await onto.set_revision(db, _report(), task_key=task, code="pre")
        await onto.set_revision(db, _report(), task_key=task, code="dv1", supersedes=f"{task}@pre")
        await db.flush()
        db.add(OntoRelation(relation="supersedes", src_type="cad_revision", src_key=f"{task}@dv1", dst_type="cad_revision",
                            dst_key=f"{task}@C1", source=SOURCE_HUB, deleted=False))
        db.add(OntoRelation(relation="revision_of", src_type="cad_revision", src_key=f"{task}@C1", dst_type="plm_task",
                            dst_key=task, source=SOURCE_HUB, deleted=False))
        await db.commit()
        line = {x["code"]: x for x in await onto.history(db, task)}
        assert sorted(line) == ["dv1", "pre"] and line["dv1"]["supersedes"] == f"{task}@pre", line
        assert await onto._prev_of(db, f"{task}@dv1") == f"{task}@pre"
    finally:
        await _clean(db, task)


async def test_an_unknown_task_has_an_empty_history(db, task):
    assert await onto.history(db, task) == []


# ── 배선 — 인제스트·PATCH 가 실제로 잇는가 ─────────────────────────────────
# 도메인 로직이 맞아도 **부르는 곳이 없으면** 아무 일도 안 일어난다. 그 한 줄이 조용히
# 사라지는 것이 가장 흔한 실패다.

_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")


async def _mk_user_session(db):
    from app.models import Session, User
    from app.shared import security, storage
    u = User(email=f"rev_{ulid.new().str}@kooremapper.test",
             password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    sid = ulid.new().str
    s = Session(id=sid, user_id=u.id, name="rev-test",
                storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.commit()
    await db.refresh(s)
    storage.ensure_session_dir(u.id, sid)
    return u, s


async def _drop_user_session(db, u, s):
    from app.models import ImpactReport as IR
    from app.models import Session, SessionFile, User
    from app.shared import storage
    await db.execute(delete(IR).where(IR.session_id == s.id))
    await db.execute(delete(SessionFile).where(SessionFile.session_id == s.id))
    await db.execute(delete(Session).where(Session.id == s.id))
    await db.execute(delete(User).where(User.id == u.id))
    await db.commit()
    d = storage.session_abs_dir(u.id, s.id)
    if d.exists():
        import shutil
        shutil.rmtree(d, ignore_errors=True)


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
async def test_ingesting_with_eng_meta_links_the_revision(db, task):
    """★종단 — 과제·개정을 적어 올리면 **선이 생겨 있어야** 한다."""
    from app.modules.reports import services as rsvc
    u, s = await _mk_user_session(db)
    try:
        rep = await rsvc.ingest_report(db, s, filename="Test_001_report.html",
                                       raw=_SPHERE.read_bytes(),
                                       project=task, dev_rev="dv2")
        line = await onto.history(db, task)
        assert [x["code"] for x in line] == ["dv2"], line
        assert line[0]["reports"] == [rep.id]
        assert line[0]["rev_source"] == "eng_meta", "자동 경로가 남긴 근거여야 한다"
        assert await onto.mismatch(db, rep) is None
    finally:
        await _drop_user_session(db, u, s)
        await _clean(db, task)


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
async def test_ingesting_without_eng_meta_links_nothing_and_still_succeeds(db):
    """메타는 **선택**이다 — 안 채운 리포트가 아예 안 들어오면 그것이 훨씬 비싸다."""
    from app.modules.reports import services as rsvc
    u, s = await _mk_user_session(db)
    try:
        rep = await rsvc.ingest_report(db, s, filename="Test_001_report.html",
                                       raw=_SPHERE.read_bytes())
        assert rep.id
        assert await _edges(db, onto.REL_MEASURED, src_key=rep.id) == []
    finally:
        await _drop_user_session(db, u, s)


@pytest.mark.skipif(not _SPHERE.exists(), reason="sphere 샘플 없음")
async def test_patching_the_meta_moves_the_link(db, task):
    """`eng_meta` 를 손으로 고치면 선이 **뒤처지지 않는다.**"""
    from app.modules.reports import services as rsvc
    u, s = await _mk_user_session(db)
    try:
        rep = await rsvc.ingest_report(db, s, filename="Test_001_report.html",
                                       raw=_SPHERE.read_bytes(),
                                       project=task, dev_rev="dv1")
        await rsvc.update_report_meta(db, rep, dev_rev="pv3")
        line = await onto.history(db, task)
        codes = {x["code"] for x in line}
        assert "pv3" in codes, line
        assert rep.id in [r for x in line if x["code"] == "pv3" for r in x["reports"]]
    finally:
        await _drop_user_session(db, u, s)
        await _clean(db, task)


# ── 되돌리기 — 확정에 되돌릴 길이 없으면 반쪽이다 ─────────────────────────

async def test_unlinking_leaves_the_revision_object(db, task):
    """★개정 객체를 지우면 그 판에 달린 다른 리포트와 `supersedes` 줄이 끊긴다 —
    되돌릴 수 없는 일이다. 선만 끊으면 다시 이을 수 있다."""
    try:
        r1, r2 = _report(), _report()
        await onto.set_revision(db, r1, task_key=task, code="dv1")
        await onto.set_revision(db, r2, task_key=task, code="dv1")
        await db.commit()
        got = await onto.unlink_revision(db, r1)
        await db.commit()
        assert got["ok"] and got["was"] == [f"{task}@dv1"]
        line = await onto.history(db, task)
        assert [x["code"] for x in line] == ["dv1"], "개정 객체가 사라졌다"
        assert line[0]["reports"] == [r2.id], "남은 리포트까지 끊겼다"
        # 다시 이을 수 있다
        await onto.set_revision(db, r1, task_key=task, code="dv1")
        await db.commit()
        assert sorted((await onto.history(db, task))[0]["reports"]) == sorted([r1.id, r2.id])
    finally:
        await _clean(db, task)


async def test_unlinking_what_is_not_linked_says_so(db, task):
    got = await onto.unlink_revision(db, _report())
    assert got["ok"] is False and got["error"] == "not_linked"


async def test_an_alias_can_actually_be_removed(db, task):
    """★`confirm_alias` 가 "먼저 떼야 한다" 고 말하는데 뗄 길이 없었다 —
    **불가능한 것을 지시하는 오류 메시지**가 가장 나쁘다."""
    from app.models import OntoAlias, SOURCE_HUB
    a, b = f"A-{task}", f"B-{task}"
    try:
        db.add(OntoObject(type_slug="plm_task", key=a, label="가", source=SOURCE_HUB,
                          properties={}))
        db.add(OntoObject(type_slug="plm_task", key=b, label="나", source=SOURCE_HUB,
                          properties={}))
        await db.flush()
        await onto.confirm_alias(db, alias="같은말", key=a, by="x")
        await db.commit()
        refused = await onto.confirm_alias(db, alias="같은말", key=b, by="y")
        assert refused["error"] == "already_bound"
        # 오류가 지시한 대로 뗀다 — 그 길이 **있어야** 한다
        off = await onto.remove_alias(db, alias="같은말")
        await db.commit()
        assert off["ok"] and off["was"] == a
        again = await onto.confirm_alias(db, alias="같은말", key=b, by="y")
        await db.commit()
        assert again["ok"] and again["key"] == b
    finally:
        await db.execute(delete(OntoAlias).where(OntoAlias.alias == "같은말"))
        await db.execute(delete(OntoObject).where(OntoObject.key.in_([a, b])))
        await db.commit()


async def test_removing_an_alias_does_not_break_what_was_already_linked(db, task):
    """별칭은 "다음부터 이렇게 붙여라" 는 규칙이고, 과거에 붙인 것은 **사람이 확정한 사실**이다."""
    from app.models import OntoAlias, SOURCE_HUB
    try:
        db.add(OntoObject(type_slug="plm_task", key=task, label="과제", source=SOURCE_HUB,
                          properties={}))
        await db.flush()
        await onto.confirm_alias(db, alias="우리말", key=task, by="x")
        rep = _report()
        await onto.set_revision(db, rep, task_key=task, code="dv1")
        await db.commit()
        await onto.remove_alias(db, alias="우리말")
        await db.commit()
        line = await onto.history(db, task)
        assert line and line[0]["reports"] == [rep.id], "별칭을 떼면서 이어 둔 것까지 끊었다"
    finally:
        await db.execute(delete(OntoAlias).where(OntoAlias.alias == "우리말"))
        await _clean(db, task)


async def test_removing_a_missing_alias_is_not_a_quiet_success(db):
    got = await onto.remove_alias(db, alias="없는말")
    assert got["ok"] is False and got["error"] == "not_found"


# ── 개정 간 비교 — 이 기능의 목적 ────────────────────────────────────────

async def _rep_with(db, s, *, code, stress=None, g=None, sev=None, cases=0):
    from app.models import ImpactReport as IR
    r = IR(id=ulid.new().str, session_id=s.id, user_id=s.user_id, kind="sphere",
           worst_stress=stress, worst_g=g, max_severity=sev, n_cases=cases,
           eng_meta={"dev_revision": {"code": code}})
    db.add(r)
    await db.flush()
    return r


async def test_compare_puts_the_revisions_side_by_side(db, task):
    u, s = await _mk_user_session(db)
    try:
        a = await _rep_with(db, s, code="dv1", stress=800, g=120, sev="WARNING", cases=10)
        b = await _rep_with(db, s, code="pv1", stress=950, g=140, sev="CRITICAL", cases=12)
        await onto.set_revision(db, a, task_key=task, code="dv1")
        await onto.set_revision(db, b, task_key=task, code="pv1",
                                supersedes=f"{task}@dv1")
        await db.commit()
        got = await onto.compare(db, task)
        assert [r["code"] for r in got["revisions"]] == ["dv1", "pv1"]
        first, second = got["revisions"]
        assert (first["worst_stress"], first["worst_g"]) == (800, 120)
        assert second["max_severity"] == "CRITICAL"
        assert second["d_worst_stress"] == 150, "앞 판 대비 변화를 내야 한다"
        assert first["d_worst_stress"] is None, "첫 판에는 앞이 없다"
        # 둘째 판의 리포트가 GPa 단위계여도 MPa 로 견준다
        b.worst_stress, b.summary = 0.95, {"unit_system": {"id": "kg-mm-ms", "detected": True}}
        await db.commit()
        again = (await onto.compare(db, task))["revisions"][1]
        assert (again["worst_stress"], again["d_worst_stress"]) == (pytest.approx(950), pytest.approx(150)), "GPa 값을 그대로 뺐다"
    finally:
        await _drop_user_session(db, u, s)
        await _clean(db, task)


async def test_compare_gathers_from_every_report_on_a_revision(db, task):
    """★판마다 리포트가 여럿일 수 있다 — 하나를 골라 대표로 삼으면 비교가 거짓이 된다.
    몇 건에서 모았는지를 함께 낸다(한 건과 열 건의 최악값은 같은 뜻이 아니다)."""
    u, s = await _mk_user_session(db)
    try:
        a = await _rep_with(db, s, code="dv1", stress=700, sev="INFO", cases=4)
        b = await _rep_with(db, s, code="dv1", stress=910, sev="CRITICAL", cases=6)
        await onto.set_revision(db, a, task_key=task, code="dv1")
        await onto.set_revision(db, b, task_key=task, code="dv1")
        await db.commit()
        rev = (await onto.compare(db, task))["revisions"][0]
        assert rev["worst_stress"] == 910 and rev["max_severity"] == "CRITICAL"
        assert rev["n_cases"] == 10
        assert rev["measured_from"] == 2, "몇 건에서 모았는지 말해야 한다"
    finally:
        await _drop_user_session(db, u, s)
        await _clean(db, task)


async def test_compare_never_turns_a_missing_number_into_zero(db, task):
    """★0 은 「쟀는데 0」 으로 읽힌다 — 안 잰 것과 다르다."""
    u, s = await _mk_user_session(db)
    try:
        a = await _rep_with(db, s, code="pre")        # 숫자가 전부 None
        await onto.set_revision(db, a, task_key=task, code="pre")
        await db.commit()
        rev = (await onto.compare(db, task))["revisions"][0]
        assert rev["worst_stress"] is None and rev["worst_g"] is None
        assert rev["max_severity"] is None
        assert rev["d_worst_stress"] is None
    finally:
        await _drop_user_session(db, u, s)
        await _clean(db, task)


async def test_compare_on_an_unknown_task_says_so(db, task):
    # KR-07 — 거울에도 없고 개정도 없는 과제는 unknown_task 로 말한다('개정 없음'과 다르다).
    got = await onto.compare(db, task)
    assert got["revisions"] == [] and got["task_found"] is False and got["reason"] == "unknown_task"
