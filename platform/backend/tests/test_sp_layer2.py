# SP 받는 쪽 층 2 — 허브 식별자 바뀜 · 합침을 우리 개정 · 별칭에 반영하고, 과제 검색이 별칭 · 순위를 안다(키트 10-21 §6)
"""층 1(사본)은 시험장 8단계가 채점한다(`test_sp_testbed.py`). 층 2 는 매핑이 플랫폼마다 달라 채점기가 없다 — 키트 §8.1 이
「SP key 로 적은 결과를 이 플랫폼의 표로 옮겨 시험에 넣는다」 고 한다. 우리 표는 개정(`<과제>@<코드>`) · 우리 선 · 별칭이다.

  식별자 바뀜 — 같은 것이다. **같은 개정 행**의 key 만 바뀌고 리포트 선 · 앞 판 선 · 별칭이 따라간다(새 행을 만들지 않는다).
  합침 — 저절로 옮기지 않는다(사용자 결정 10-30). 알리고, 관리자가 누르면 옮긴다.
  검색 — 순위를 매긴 **뒤** 자른다(포털 KR-16 다시) · 허브 별칭 · 우리 별칭도 본다(KR-01 다시).

층 1 은 실제 수신부(`sp_core.save_rows`)로 흉내 낸다 — 손으로 사본 행을 고치면 층 1 이 실제로 남기는 것(옛 → 새 표 등)과
어긋날 수 있다. 서비스 시험은 한 트랜잭션 안에서 돌리고 되돌린다. 라우트 시험만 커밋하고 치운다.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ulid
from sqlalchemy import delete, or_, select, update

from app.models import (SOURCE_HUB, ImpactReport, OntoAlias, OntoObject, OntoPreviousKey, OntoRelation,
                        Session, User)
from app.modules.ontology import services as onto
from app.runner import sp_core

pytestmark = pytest.mark.asyncio(loop_scope="session")
P = "/api/v1"


def _tag() -> str:
    return ulid.new().str.lower()          # 통째로 — 앞자리는 시각이라 잘라 쓰면 1초 안에 겹친다(시험 격리)


def _report(*, project: str = "", code: str = "") -> ImpactReport:
    em = {"project": project, "dev_revision": {"code": code}} if project else None
    return ImpactReport(id=ulid.new().str, session_id="s", user_id=1, kind="sphere", eng_meta=em, n_cases=0)


async def _hub(db, type_slug: str, *rows: dict) -> dict:
    """허브 한 쪽을 실제 수신부로 받는다."""
    return await sp_core.save_rows(db, type_slug, [{"status": "active", "updated_at": "T1", **r} for r in rows])


async def _task(db, key: str, **props) -> None:
    await _hub(db, onto.TYPE_TASK, {"key": key, "label": f"과제 {key}", "properties": props})


async def _rev(db, rep: ImpactReport, task: str, code: str, **kw) -> str:
    got = await onto.set_revision(db, rep, task_key=task, code=code, source="manual", decided_by="t@x", **kw)
    assert got["ok"], got
    return got["key"]


async def _legacy(db, rep: ImpactReport) -> None:
    """이 리포트의 선을 **옛 꼴**로 — 운영 main 이 쓴 선에는 누가 이었는지(`link_source`)가 없다(`properties` null)."""
    edge = (await db.execute(select(OntoRelation).where(
        OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
        OntoRelation.src_key == rep.id, OntoRelation.deleted.is_(False)))).scalar_one()
    edge.properties = None
    await db.flush()


async def _machine(db, rep: ImpactReport, task: str, code: str, source: str = "eng_meta") -> dict:
    """기계 길(인제스트의 글자 그대로 잇기 · 자동 잇기)로 잇는다 — 결과를 그대로 돌려준다(거절도 값이다)."""
    return await onto.set_revision(db, rep, task_key=task, code=code, source=source)


async def _our_edges(db, relation: str, **where) -> list[OntoRelation]:
    stmt = select(OntoRelation).where(OntoRelation.relation == relation, OntoRelation.source == "dynaforge",
                                      OntoRelation.deleted.is_(False))
    for k, v in where.items():
        stmt = stmt.where(getattr(OntoRelation, k) == v)
    return (await db.execute(stmt)).scalars().all()


async def _rev_obj(db, key: str) -> OntoObject | None:
    return (await db.execute(select(OntoObject).where(
        OntoObject.type_slug == onto.TYPE_REVISION, OntoObject.key == key))).scalar_one_or_none()


# ── 식별자 바뀜 — 저절로 옮긴다 ───────────────────────────────────────────────

@pytest.mark.parametrize("how", ["rename", "fold"])
async def test_an_unlink_record_moves_with_the_revision_it_names(db, how):
    """사람이 끊은 기록(그 판을 가리킨 끊은 표시)도 판과 함께 옮긴다 — 이름 바뀜이면 새 key 로, 합침 옮기기의 접기면 남는 판으로. 예전엔 살아
    있는 선만 옮겨 기록이 사라진 key · 숨은 판을 가리켰다(개정 보기의 `unlinked.was` 가 없는 판을 말했다 — 다음 판 목록 11-15). 기록은
    리포트마다 찾으므로 막는 것은 그대로다 — 자동 잇기는 건너뛴다."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        cut = _report(project=a, code="dv1")
        await _rev(db, cut, a, "dv1")
        assert (await onto.unlink_revision(db, cut, by="o@x"))["ok"]
        if how == "rename":
            await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
            got = await onto.reflect_after_sync(db)
            assert got["revisions"] >= 1 and not got["deferred"], got
        else:
            await _rev(db, _report(project=b, code="dv1"), b, "dv1")         # 남는 판 — 접힌다
            await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})
            got = await onto.move_merged_task(db, a, by="admin@x")
            assert got["ok"] and got["collapsed"] == 1, got
        assert (await onto.unlinked_reports(db, [cut.id]))[cut.id]["was"] == [f"{b}@dv1"]
        assert [m.dst_key for m in await onto.unlink_rows(db, cut.id)] == [f"{b}@dv1"]
    finally:
        await db.rollback()


async def test_the_revision_a_fold_lands_on_records_the_move_too(db):
    """합침 옮기기가 판을 남는 판으로 접으면 남는 판의 옮긴 기록(`moves`)에도 그 줄을 적는다 — 누가 · 왜(관리자 메모) 옮겼는지가 접힌
    판(숨은 행)에만 남아 남는 판에서는 보이지 않았다(다음 판 목록 11-15 「접힌 판을 받은 판의 감사 줄」)."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _rev(db, _report(project=a, code="dv1"), a, "dv1")
        await _rev(db, _report(project=b, code="dv1"), b, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})
        got = await onto.move_merged_task(db, a, by="admin@x", note="같은 과제다")
        assert got["ok"] and got["collapsed"] == 1, got
        last = (await _rev_obj(db, f"{b}@dv1")).properties["moves"][-1]
        assert (last["from"], last["to"], last["by"], last["why"]) == (f"{a}@dv1", f"{b}@dv1", "admin@x",
                                                                         f"{onto.MOVE_MERGE} — 같은 과제다"), last
    finally:
        await db.rollback()


async def test_a_renamed_task_carries_our_revisions_reports_and_aliases(db):
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        r1, r2 = _report(project=a, code="dv1"), _report(project=a, code="dv2")
        first = await _rev(db, r1, a, "dv1")
        await _rev(db, r2, a, "dv2", supersedes=first)
        assert (await onto.confirm_alias(db, alias=f"free-{t}", key=a))["ok"]

        await _hub(db, onto.TYPE_TASK, {"key": b, "label": f"과제 {b}", "renamed_from": a, "previous_keys": [a],
                                        "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["revisions"] >= 2 and got["aliases"] >= 1, got

        line = await onto.history(db, b)
        assert [(x["code"], x["reports"]) for x in line] == [("dv1", [r1.id]), ("dv2", [r2.id])], line
        assert line[1]["supersedes"] == f"{b}@dv1", "앞 판 선이 따라오지 않았다"
        assert await onto.history(db, a) == [], "옛 과제명에 개정이 남았다"
        # 같은 개정 행이다 — 새로 만든 것이 아니다(키트 §6)
        moved = await _rev_obj(db, f"{b}@dv1")
        assert moved is not None and f"{a}@dv1" in (moved.previous_keys or []), moved
        assert moved.properties["moves"][-1]["why"] == onto.MOVE_RENAME
        assert await _rev_obj(db, f"{a}@dv1") is None
        assert [e.dst_key for e in await _our_edges(db, onto.REL_OF, src_key=f"{b}@dv1")] == [b]
        assert (await db.execute(select(OntoAlias.key).where(OntoAlias.alias == f"free-{t}"))).scalar_one() == b

        # 옛 과제명으로 와도 지금 것으로 푼다 — 안 풀면 옛 key 로 같은 판이 하나 더 생긴다
        assert await onto.resolve_task(db, a) == (b, "previous_key")
        late = _report(project=a, code="dv1")
        assert (await onto.link_from_eng_meta(db, late))["key"] == f"{b}@dv1"
        assert await _rev_obj(db, f"{a}@dv1") is None
        mm = await onto.mismatch(db, r1)
        assert mm and mm["kind"] == "renamed", mm      # 「다르다」 가 아니라 그 사실을 말한다

        again = await onto.reflect_after_sync(db)       # 매번 전체 대조 — 두 번째는 옮길 것이 없다
        assert [x["code"] for x in await onto.history(db, b)] == ["dv1", "dv2"], again
    finally:
        await db.rollback()


@pytest.mark.parametrize("how", ["definition", "database"])
async def test_bridges_that_cannot_be_read_skip_only_the_bridge_ends(db, monkeypatch, how):
    """층 2 의 ④(코어 다리 사람 선의 끝 옮기기)가 다리 정의(파일)를 못 읽거나 DB 에서 깨져도 나머지(과제 이름 바뀜 → 우리 개정 · 리포트 선 ·
    별칭)는 돈다 — ④ 만 건너뛰고 `bridge_ends_error` 에 짧은 꼴로 적는다(다시 붙일 때의 `keep_on_reattach` 와 같은 자세). 예전엔 반영
    전체가 깨져 과제 이름 바뀜도 옮기지 못했다(검토 rv_beta2 탐침 3 — 별칭이 옛 key 에 남았다). DB 에서 깨진 것은 그 읽기의 저장점만
    되감는다 — 뒤의 옮기기가 깨진 트랜잭션에서 돌지 않는다."""
    from sqlalchemy import text as sql

    from app.modules.reports import bridges as br
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        rep = _report(project=a, code="dv1")
        await _rev(db, rep, a, "dv1")
        assert (await onto.confirm_alias(db, alias=f"free-{t}", key=a))["ok"]
        await _hub(db, onto.TYPE_TASK, {"key": b, "label": f"과제 {b}", "renamed_from": a, "previous_keys": [a],
                                        "updated_at": "T2"})
        if how == "definition":
            def unreadable():
                raise ValueError("다리 정의를 못 읽었다(시험)")
            monkeypatch.setattr(br, "bridges", unreadable)
            want = "ValueError"
        else:
            async def broken(sdb):
                await sdb.execute(sql("select 1/0"))
            monkeypatch.setattr(br, "renamed_human_ends", broken)
            want = "DivisionByZeroError"
        got = await onto.reflect_after_sync(db)
        assert want in got["bridge_ends_error"] and got["revisions"] >= 1 and got["aliases"] >= 1, got
        assert (await db.execute(select(OntoAlias.key).where(OntoAlias.alias == f"free-{t}"))).scalar_one() == b
        assert [(x["code"], x["reports"]) for x in await onto.history(db, b)] == [("dv1", [rep.id])]
        assert await onto.history(db, a) == []
    finally:
        await db.rollback()


async def test_a_rename_onto_a_revision_we_already_have_folds_into_it(db):
    """B 로 이미 받은 뒤에 「A 가 B 로 바뀜」 이 오면(오래 안 받았을 때) A 쪽 판은 B 쪽 같은 판으로 접힌다 — 지우지 않는다."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        ra, rb = _report(), _report()
        await _rev(db, ra, a, "dv1")
        await _rev(db, rb, b, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["collapsed"] >= 1, got
        line = await onto.history(db, b)
        assert [(x["code"], sorted(x["reports"])) for x in line] == [("dv1", sorted([ra.id, rb.id]))], line
        old = await _rev_obj(db, f"{a}@dv1")
        assert old is not None and old.deleted and old.merged_into == f"{b}@dv1", "접힌 판은 비활성으로 남는다"
    finally:
        await db.rollback()


# ── 접을 때 사람이 정한 것은 남는다(재검토 11-14 F-01 · F-02 · F-15) ─────────────────────────

async def test_an_old_line_on_a_persons_revision_reads_as_a_persons_line(db):
    """운영 main 이 쓴 선에는 표시가 없다. 서버는 그 선을 「판이 사람 판이면 사람 선」 으로 지킨다(`_human_link`) — 패널이 읽는
    `linked.source` 도 같은 답을 해야 한다. 안 그러면 배포 직후 사람이 확정해 둔 리포트 전부에서 ✓ 가 사라진다(재검토 11-14 F-15)."""
    t = _tag()
    a = f"L2A-{t}"
    try:
        await _task(db, a)
        r_h, r_m = _report(), _report()
        await _rev(db, r_h, a, "dv1")
        assert (await _machine(db, r_m, a, "dv2"))["ok"]
        await _legacy(db, r_h)
        await _legacy(db, r_m)
        assert (await onto.linked_revision(db, r_h))["source"] == "manual"
        assert (await onto.linked_revision(db, r_m))["source"] is None, "기계 판의 옛 선은 누가 이었는지 적힌 것이 없다"
        # 서버의 판정과 같은 답이다 — 기계는 사람 선을 못 옮기고, 기계 선은 옮긴다
        assert (await _machine(db, r_h, a, "dv3", onto.SOURCE_RULE)).get("error") == "kept_manual"
        assert (await _machine(db, r_m, a, "dv3", onto.SOURCE_RULE))["ok"]
    finally:
        await db.rollback()


async def test_a_hand_confirmation_on_a_machine_revision_leaves_the_other_old_lines_machine(db):
    """기계 판에 누가 **자기 리포트를** 손으로 확정하면 그 판은 사람 판이 된다. 그 판에 얹혀 있던 남의 옛 선(표시 없는 선 — 운영 main 의
    기계 길이 이었다)이 그때부터 사람 선으로 읽히면, 아무도 확정한 적 없는 리포트에 ✓ 가 뜨고 그 주인이 메타를 고쳐도 선이 안 옮는다
    (재검토 11-15 RF-B-1). 확정하는 그때 그 옛 선에 기계가 이었다고 적는다 — 접을 때와 같은 규칙이다."""
    t = _tag()
    a = f"L2A-{t}"
    try:
        await _task(db, a)
        r_me, r_old, r_new = _report(), _report(), _report()
        for r in (r_me, r_old, r_new):
            assert (await _machine(db, r, a, "dv1"))["ok"]
        await _legacy(db, r_me)                               # 운영 main 이 이은 선 — 표시가 없다
        await _legacy(db, r_old)
        await _rev(db, r_me, a, "dv1")                        # 한 사람이 제 리포트를 그 판에 확정한다 → 사람 판
        assert (await _rev_obj(db, f"{a}@dv1")).properties["rev_source"] == "manual"
        got = {r.id: (await onto.linked_revision(db, r))["source"] for r in (r_me, r_old, r_new)}
        assert got == {r_me.id: "manual", r_old.id: "eng_meta", r_new.id: "eng_meta"}, got
        # 서버의 판정도 같다 — 확정한 리포트만 기계가 못 옮기고, 남의 리포트는 예전처럼(운영 main 과 같이) 옮긴다
        assert (await _machine(db, r_me, a, "dv2")).get("error") == "kept_manual"
        assert (await _machine(db, r_old, a, "dv2"))["ok"], "남의 옛 선이 사람 선으로 굳었다"
        assert (await _machine(db, r_new, a, "dv2"))["ok"]
    finally:
        await db.rollback()


async def test_a_hand_confirmation_on_a_persons_revision_writes_nothing_on_the_other_old_lines(db):
    """이미 사람 판인 판에 다른 사람이 제 리포트를 확정할 때는 남의 옛 선에 아무것도 적지 않는다 — 그 옛 선은 먼저 확정한 사람의 것일 수
    있다(조심 쪽 그대로). 적으면 배포 뒤 두 번째 확정이 첫 사람의 ✓ 를 지운다."""
    t = _tag()
    a = f"L2A-{t}"
    try:
        await _task(db, a)
        r_first, r_second = _report(), _report()
        await _rev(db, r_first, a, "dv1")
        await _legacy(db, r_first)                            # 운영 main 에서 확정한 선 — 표시가 없다
        await _rev(db, r_second, a, "dv1")
        assert (await _our_edges(db, onto.REL_MEASURED, src_key=r_first.id))[0].properties is None, "옛 선에 뭔가 적었다"
        assert (await onto.linked_revision(db, r_first))["source"] == "manual"
        assert (await _machine(db, r_first, a, "dv2")).get("error") == "kept_manual"
    finally:
        await db.rollback()


async def test_a_fold_keeps_what_a_person_decided(db):
    """A 가 B 로 바뀌었는데 B 에 같은 코드의 **기계 판**이 이미 있다(받기 전에 새 이름으로 반입이 왔다 · 미뤄진 옮기기 사이에 잇기가
    돌았다). 접을 때 남는 판이 사람이 정한 것(누가 · 언제 · 메모 · 앞 판)을 받고, 사람이 이은 옛 선은 사람 선으로 남는다 — 예전엔 남는
    판이 기계 판 그대로라 다음 자동 잇기가 사람의 옛 선을 옮겼다(재검토 11-14 F-01)."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _task(db, c)
        r_prev, r_h, r_m = _report(), _report(), _report()
        prev = await _rev(db, r_prev, a, "pv1")
        await _rev(db, r_h, a, "dv1", supersedes=prev, note="사람이 정했다")
        assert (await _machine(db, r_m, b, "dv1"))["ok"]
        await _legacy(db, r_h)                           # 둘 다 운영 main 이 쓴 꼴 — 표시가 없다
        await _legacy(db, r_m)
        was = dict((await _rev_obj(db, f"{a}@dv1")).properties)

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["collapsed"] >= 1 and not got["deferred"], got

        kept = (await _rev_obj(db, f"{b}@dv1")).properties
        assert [kept.get(k) for k in ("rev_source", "decided_by", "decided_at", "note", "note_by")] == \
               ["manual", "t@x", was["decided_at"], "사람이 정했다", "t@x"], kept     # 메모는 쓴 사람과 한 벌로 옮는다
        line = {x["code"]: x for x in await onto.history(db, b)}
        assert line["dv1"]["supersedes"] == f"{b}@pv1", "앞 판 선이 접힌 판에 남았다"
        assert sorted(line["dv1"]["reports"]) == sorted([r_h.id, r_m.id]), line
        # 사람의 옛 선은 사람 선으로 읽히고, 남는 판에 있던 기계의 옛 선은 기계 선 그대로다
        assert (await onto.linked_revision(db, r_h))["source"] == "manual"
        assert (await onto.linked_revision(db, r_m))["source"] == "eng_meta"
        assert (await _machine(db, r_h, c, "dv2", onto.SOURCE_RULE)).get("error") == "kept_manual"
        assert (await _machine(db, r_m, c, "dv2", onto.SOURCE_RULE))["ok"], "기계 선이 사람 선으로 굳었다"
    finally:
        await db.rollback()


async def test_a_machine_revision_folding_into_a_persons_keeps_its_old_line_a_machines(db):
    """거꾸로 — A 쪽이 기계 판이고 B 쪽이 사람 판이다. 접으면 기계의 옛 선(표시 없음)이 사람 판에 얹힌다 — 예전엔 그때부터 사람 선으로
    읽혀 자동 잇기가 다시는 못 옮겼다. 접기 전에 그 선에 기계가 이었다고 적는다(재검토 11-14 F-01 · F-02 의 뒷면)."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _task(db, c)
        r_m, r_h = _report(), _report()
        assert (await _machine(db, r_m, a, "dv1"))["ok"]
        await _rev(db, r_h, b, "dv1", note="B 쪽 사람")
        await _legacy(db, r_m)
        await _legacy(db, r_h)
        was = dict((await _rev_obj(db, f"{b}@dv1")).properties)

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["collapsed"] >= 1 and not got["deferred"], got

        kept = (await _rev_obj(db, f"{b}@dv1")).properties
        assert [kept.get(k) for k in ("rev_source", "decided_by", "decided_at", "note")] == \
               ["manual", "t@x", was["decided_at"], "B 쪽 사람"], kept
        assert (await onto.linked_revision(db, r_m))["source"] == "eng_meta"
        assert (await onto.linked_revision(db, r_h))["source"] == "manual"
        assert (await _machine(db, r_h, c, "dv2", onto.SOURCE_RULE)).get("error") == "kept_manual"
        assert (await _machine(db, r_m, c, "dv2", onto.SOURCE_RULE))["ok"], "기계 선이 사람 선으로 굳었다"
    finally:
        await db.rollback()


async def test_a_fold_of_two_persons_revisions_keeps_the_one_that_stays(db):
    """둘 다 사람 판이면 남는 판의 것이 남는다(누가 · 메모 · 앞 판) — 접힌 판의 것은 그 판 행에 기록으로 남는다. 옛 선은 양쪽 다
    사람 선이라 적을 것이 없다."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        r_a1, r_a2, r_b1, r_b2 = _report(), _report(), _report(), _report()
        a1 = await _rev(db, r_a1, a, "dv1")
        assert (await onto.set_revision(db, r_a2, task_key=a, code="dv2", source="manual", decided_by="a@x",
                                        note="A 쪽", supersedes=a1))["ok"]
        b1 = await _rev(db, r_b1, b, "pv1")
        assert (await onto.set_revision(db, r_b2, task_key=b, code="dv2", source="manual", decided_by="b@x",
                                        note="B 쪽", supersedes=b1))["ok"]
        await _legacy(db, r_a2)
        await _legacy(db, r_b2)

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["revisions"] >= 1 and got["collapsed"] >= 1 and not got["deferred"], got

        kept = (await _rev_obj(db, f"{b}@dv2")).properties
        assert (kept.get("rev_source"), kept.get("decided_by"), kept.get("note")) == ("manual", "b@x", "B 쪽"), kept
        folded = (await _rev_obj(db, f"{a}@dv2")).properties
        assert (folded.get("decided_by"), folded.get("note")) == ("a@x", "A 쪽"), folded
        line = {x["code"]: x for x in await onto.history(db, b)}
        assert line["dv2"]["supersedes"] == b1, "남는 판의 앞 판이 바뀌었다"
        ahead = [e.dst_key for e in await _our_edges(db, onto.REL_SUPERSEDES, src_key=f"{b}@dv2")]
        assert ahead == [b1], "남는 판에 앞 판 선이 둘이 됐다"
        assert f"{a}@dv2 → {b}@dv1" in got["dropped"], f"남는 판으로 못 옮긴 앞 판 선을 알리지 않았다: {got['dropped']}"
        for rep in (r_a2, r_b2):
            mine = await onto.linked_revision(db, rep)
            assert (mine["key"], mine["source"]) == (f"{b}@dv2", "manual"), mine
            assert (await _our_edges(db, onto.REL_MEASURED, src_key=rep.id))[0].properties is None, "옛 선에 뭔가 적었다"
    finally:
        await db.rollback()


async def test_a_fold_of_two_machine_revisions_writes_nothing_on_the_old_lines(db):
    """둘 다 기계 판이면 옛 선에 아무것도 적지 않는다 — 누가 이었는지 모르는 선은 모르는 채로 둔다(적는 것은 접어서 뜻이 바뀔
    때뿐이다)."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _task(db, c)
        r1, r2 = _report(), _report()
        assert (await _machine(db, r1, a, "dv1"))["ok"]
        assert (await _machine(db, r2, b, "dv1"))["ok"]
        await _legacy(db, r1)
        await _legacy(db, r2)

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["collapsed"] >= 1 and not got["deferred"], got

        assert (await _rev_obj(db, f"{b}@dv1")).properties.get("rev_source") == "eng_meta"
        for rep in (r1, r2):
            mine = await onto.linked_revision(db, rep)
            assert (mine["key"], mine["source"]) == (f"{b}@dv1", None), mine
            assert (await _machine(db, rep, c, "dv2", onto.SOURCE_RULE))["ok"]
    finally:
        await db.rollback()


async def test_a_fold_carries_the_line_to_a_previous_revision_that_already_moved(db):
    """앞 판이 먼저 옮겨진 차례(key 차례 — dv1 다음 dv2)에서도 앞 판 선이 남는 판으로 간다 — 그때 앞 판은 이미 새 이름이다."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        r1, r2, r_m = _report(), _report(), _report()
        first = await _rev(db, r1, a, "dv1")
        await _rev(db, r2, a, "dv2", supersedes=first)
        assert (await _machine(db, r_m, b, "dv2"))["ok"]

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["revisions"] >= 1 and got["collapsed"] >= 1 and not got["deferred"], got
        assert not [d for d in got["dropped"] if t in d], got["dropped"]

        line = {x["code"]: x for x in await onto.history(db, b)}
        assert line["dv2"]["supersedes"] == f"{b}@dv1", line
        assert await onto._ancestors(db, f"{b}@dv2") == {f"{b}@dv2", f"{b}@dv1"}
    finally:
        await db.rollback()


async def test_a_fold_carries_the_previous_revision_the_history_shows(db):
    """한 판에 앞 판 선이 **둘**일 수 있다 — 사람이 `dv3` 을 앞 판 `dv1` 로 확정했다가 `dv2` 로 다시 확정하면 앞 선이 남았다(main 부터
    12-03 까지 — 이제 다시 확정은 옛 선을 걷는다. 이 시험은 그때의 데이터를 손으로 만든다). 개정 줄(`history`)은 나중에 만든 선을
    보인다. 접을 때 남는 판이 받는 앞 판도 그 선이어야 한다 — 예전엔 접기가 먼저 만든 선을 집어, 「dv3 의 앞은 dv2」 라던 줄이 과제
    이름이 바뀐 뒤 「dv3 의 앞은 dv1」 이 됐다(재검토 11-15 RF-B-2)."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        r1, r2, r3, r_m = _report(), _report(), _report(), _report()
        first = await _rev(db, r1, a, "dv1")
        second = await _rev(db, r2, a, "dv2")
        await _rev(db, r3, a, "dv3", supersedes=first)
        # 12-03 전의 다시 확정 — 옛 선(dv3 → dv1)을 걷지 않고 나중 선(dv3 → dv2)을 더했다. 그 데이터를 손으로 둔다
        db.add(OntoRelation(relation=onto.REL_SUPERSEDES, src_type=onto.TYPE_REVISION, src_key=f"{a}@dv3",
                            dst_type=onto.TYPE_REVISION, dst_key=second, source="dynaforge", deleted=False))
        await db.flush()
        assert (await _machine(db, r_m, b, "dv3"))["ok"]
        ahead = sorted(e.dst_key for e in await _our_edges(db, onto.REL_SUPERSEDES, src_key=f"{a}@dv3"))
        assert ahead == [first, second], ahead
        assert {x["code"]: x for x in await onto.history(db, a)}["dv3"]["supersedes"] == second
        assert await onto._prev_of(db, f"{a}@dv3") == second, "접기가 개정 줄과 다른 앞 판을 읽는다"
        assert await onto._ancestors(db, f"{a}@dv3") == {f"{a}@dv3", first, second}, "순환 검사는 앞 판 선을 모두 따라간다"

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["collapsed"] >= 1 and not got["deferred"], got
        assert not [d for d in got["dropped"] if t in d], got["dropped"]

        line = {x["code"]: x for x in await onto.history(db, b)}
        assert line["dv3"]["supersedes"] == f"{b}@dv2", f"접은 뒤 개정 줄의 앞 판이 달라졌다: {line['dv3']}"
        assert [e.dst_key for e in await _our_edges(db, onto.REL_SUPERSEDES, src_key=f"{b}@dv3")] == [f"{b}@dv2"]
    finally:
        await db.rollback()


async def test_the_previous_revision_is_the_line_made_last_however_the_rows_are_stored(db):
    """앞 판 선이 둘일 때 개정 줄 · 접기가 **같은 선**(나중에 만든 것)을 읽는다 — 차례를 적지 않은 읽기는 행이 고쳐 쓰이면(이름 바뀜이
    선의 끝을 옮길 때 그렇다) 달라져, 서로 다른 앞 판을 말할 수 있었다(재검토 11-15 RF-B-2). 순환 검사는 선을 **모두** 따라간다 — 한 선만
    따라가면 옛 선을 거쳐 도는 줄을 놓쳤다(다음 판 목록 11-15)."""
    t = _tag()
    a = f"L2A-{t}"
    try:
        await _task(db, a)
        r1, r2, r3 = _report(), _report(), _report()
        first = await _rev(db, r1, a, "dv1")
        second = await _rev(db, r2, a, "dv2")
        await _rev(db, r3, a, "dv3", supersedes=second)
        # 나중에 만든 선 — dv3 → dv1. 12-03 전의 다시 확정은 옛 선을 걷지 않았다(이제는 걷는다) — 그 데이터를 손으로 둔다
        db.add(OntoRelation(relation=onto.REL_SUPERSEDES, src_type=onto.TYPE_REVISION, src_key=f"{a}@dv3",
                            dst_type=onto.TYPE_REVISION, dst_key=first, source="dynaforge", deleted=False))
        await db.flush()
        older = (await _our_edges(db, onto.REL_SUPERSEDES, src_key=f"{a}@dv3", dst_key=second))[0]
        # 먼저 만든 선의 행을 고쳐 쓴다(값은 그대로) — 저장 자리가 나중 선 뒤로 간다
        await db.execute(update(OntoRelation).where(OntoRelation.id == older.id).values(deleted=False))

        assert {x["code"]: x for x in await onto.history(db, a)}["dv3"]["supersedes"] == first
        assert await onto._ancestors(db, f"{a}@dv3") == {f"{a}@dv3", first, second}
        assert await onto._prev_of(db, f"{a}@dv3") == first
    finally:
        await db.rollback()


async def test_a_fold_of_two_names_holding_the_same_line_drops_nothing(db):
    """옛 이름과 새 이름이 **같은 줄**(`pre` ← `dv1`)을 따로 쥐고 있다. 접으면 두 줄은 한 줄이다 — 접히는 `dv1` 의 앞 판(`A@pre`)과
    남는 `dv1` 의 앞 판(`B@pre`)은 이번에 함께 접히는 같은 판이라, 못 옮긴 선으로 알릴 것이 없다. 판은 key 차례로 접혀(`dv1` 이
    `pre` 보다 먼저다) 그때 앞 판은 아직 옛 이름이다 — 이름 글자만 견주면 다른 판으로 읽힌다(재검토 11-15 RF-B-3)."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        ra0, ra1, rb0, rb1 = _report(), _report(), _report(), _report()
        a_pre = await _rev(db, ra0, a, "pre")
        await _rev(db, ra1, a, "dv1", supersedes=a_pre)
        b_pre = await _rev(db, rb0, b, "pre")
        await _rev(db, rb1, b, "dv1", supersedes=b_pre)

        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["collapsed"] >= 2 and not got["deferred"], got
        assert not [d for d in got["dropped"] if t in d], f"같은 줄인데 못 옮긴 선으로 알렸다: {got['dropped']}"

        assert [e.dst_key for e in await _our_edges(db, onto.REL_SUPERSEDES, src_key=f"{b}@dv1")] == [b_pre]
        line = {x["code"]: x for x in await onto.history(db, b)}
        assert line["dv1"]["supersedes"] == b_pre and sorted(line["dv1"]["reports"]) == sorted([ra1.id, rb1.id]), line
    finally:
        await db.rollback()


async def test_a_reused_old_key_is_not_resolved_away(db):
    """A→B 로 바뀐 뒤 허브가 A 라는 **새** 과제를 만들면 A 는 지금 key 다 — 옛 → 새 로 풀면 남의 개정을 옮긴다."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _task(db, a)                              # 다시 쓰인 식별자
        assert a not in await onto.renamed_keys(db, onto.TYPE_TASK)
        assert await onto.current_key(db, onto.TYPE_TASK, a) == a
        rep = _report()
        await _rev(db, rep, a, "pv1")
        await onto.reflect_after_sync(db)
        assert [x["code"] for x in await onto.history(db, a)] == ["pv1"], "새 A 의 개정을 B 로 옮겼다"
    finally:
        await db.rollback()


@pytest.mark.parametrize("reuse", ["deprecated", "deleted"])
async def test_a_deprecated_or_deleted_reuse_of_an_old_key_does_not_hide_the_rename_move(db, reuse):
    """사용자 결정 12-03 13e — A→B 로 바뀐 뒤 허브가 A 를 다시 쓴 행이 그만 쓴 것이거나 그냥 지워진 것(합침 · 옮김 표시 없음 — 있으면 다음
    시험)이면 이름 바뀜을 가리지 않는다. 층 2 는 우리 A@dv1 을 B 로 옮기고(같은 개정 행), A 라는 이름은 B 로 푼다(옛 과제명 — 살아 있는
    과제가 정한다). 예전엔 어떤 허브 행이든 A 로 있으면 이름 바뀜을 빼 A@dv1 이 옛 이름에 남았고, 그만 쓴 A 면 새 리포트도 그만 쓴 A 에
    이었다. (12-04 「판이 만들어진 때로 가른다」 — A@dv1 은 이름 바뀜을 받기 전에 생긴 판이라 옮긴다. 재사용 기간에 생긴 판은 다시 쓴 행이
    그만 썼거나 지워져도 옮기지 않는다 — 13e 는 이름 풀기(A 라는 이름)에만 남는다, 아래 시험)"""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        rep = _report(project=a, code="dv1")
        key = await _rev(db, rep, a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3",
                                        **({"status": "deprecated"} if reuse == "deprecated" else {"deleted": True})})
        row = (await db.execute(select(OntoObject).where(OntoObject.type_slug == onto.TYPE_TASK, OntoObject.key == a,
                                                         OntoObject.source == SOURCE_HUB))).scalar_one()
        assert (row.status == "deprecated") if reuse == "deprecated" else row.deleted, "이 시험은 A 를 다시 쓴 허브 행을 만든다"
        assert (await onto.renamed_keys(db, onto.TYPE_TASK)).get(a) == b
        assert await onto.current_key(db, onto.TYPE_TASK, a) == b
        got = await onto.reflect_after_sync(db)
        assert got["revisions"] >= 1 and not got["deferred"], got
        assert await _rev_obj(db, key) is None and (await _rev_obj(db, f"{b}@dv1")) is not None, "A@dv1 을 B 로 옮기지 않았다"
        assert [x["code"] for x in await onto.history(db, b)] == ["dv1"]
        assert await onto.resolve_task(db, a) == (b, "previous_key"), "A 라는 이름을 B 로 풀지 않았다"
    finally:
        await db.rollback()


@pytest.mark.parametrize("reuse", ["merged", "moved"])
async def test_a_merged_or_moved_reuse_of_an_old_key_hides_the_rename(db, reuse):
    """사용자 결정 12-04 「합친 재사용은 이름 바뀜을 가린다」 — ① 과제 A → B 이름 바뀜 ② 허브가 A 를 다시 쓰고 사람이 리포트를 A@dv2 에
    확정 ③ 허브가 다시 쓴 A 를 C 로 합친다(또는 다른 타입으로 옮긴다). 층 2 는 A@dv2 를 B 로 옮기지 않고 「합친 과제 A → C」 로 알린다(10-30
    「알리고 사람이 옮긴다」). A 라는 이름으로 새로 들어오는 리포트는 F-12 대로 합친 곳 C 로 간다. 예전엔 합쳐진 재사용 행을 그냥 지운 행처럼
    보아(13e) 사람 확정까지 B@dv2 로 저절로 옮겼고 알림이 사라졌으며, 새 A 리포트는 B 에 「exact」 로 이었다(최종 검토 12-04). 그만 쓴 ·
    그냥 지운 재사용은 앞 시험 그대로 이름 바뀜을 가리지 않는다. (12-04 「판이 만들어진 때로 가른다」 — A@dv2 를 옮기지 않는 까닭은 이제
    가림이 아니라 이름 바뀜을 받은 뒤에 생긴 판이라서다. 가림은 이름 풀기에만 쓴다)"""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    there = f"plm_moved_{t[-8:]}"
    try:
        await _task(db, a)
        await _rev(db, _report(project=a, code="dv1"), a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        first = await onto.reflect_after_sync(db)
        assert await _rev_obj(db, f"{b}@dv1") is not None, ("A@dv1 을 B 로 옮기지 않았다(이름 바뀜)", first)
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})    # 허브가 A 를 다시 쓴다
        k2 = await _rev(db, _report(project=a, code="dv2"), a, "dv2")                             # 재사용 A 에 사람 확정
        await _task(db, c)
        if reuse == "merged":
            await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": c, "updated_at": "T4"})
        else:
            await _hub(db, there, {"key": a, "label": f"옮긴 {a}", "updated_at": "T4"})
            await db.execute(update(OntoObject).where(OntoObject.type_slug == onto.TYPE_TASK, OntoObject.key == a,
                                                      OntoObject.source == SOURCE_HUB)
                             .values(deleted=True, moved_to=there))            # 층 1 이 옮겨 놓은 모양(_settle_moved)
        assert a not in await onto.renamed_keys(db, onto.TYPE_TASK)
        assert await onto.current_key(db, onto.TYPE_TASK, a) == a
        got = await onto.reflect_after_sync(db)
        assert await _rev_obj(db, k2) is not None and await _rev_obj(db, f"{b}@dv2") is None, \
            ("재사용 A 의 판(사람 확정)을 이름 바뀜 쪽으로 옮겼다", got)
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and waiting[0]["revisions"] == [k2], ("「합친 과제」 알림이 사라졌다", waiting)
        if reuse == "merged":
            assert (waiting[0]["into"], waiting[0]["movable"]) == (c, True), waiting
            assert await onto.exact_matches(db, a) == [(c, "exact")], "A 라는 이름의 새 리포트를 합친 곳으로 보내지 않았다"
        else:
            assert (waiting[0]["moved_to"], waiting[0]["movable"]) == (there, False), waiting
            assert await onto.exact_matches(db, a) == [], "다른 타입으로 옮긴 A 를 이름 바뀜 쪽으로 풀었다"
    finally:
        await db.rollback()


async def _on(db, rid: str) -> list[str]:
    """이 리포트가 지금 이어진 판(살아 있는 선)."""
    return sorted((await db.execute(select(OntoRelation.dst_key).where(
        OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_key == rid,
        OntoRelation.deleted.is_(False)))).scalars().all())


async def _alias_key(db, word: str) -> str | None:
    return (await db.execute(select(OntoAlias.key).where(OntoAlias.alias == word))).scalar_one_or_none()


# ── 판이 만들어진 때로 가른다(사용자 결정 12-04) — 이름 바뀜을 처음 받기 전에 생긴 것만 따라간다 ─────────────────────────

@pytest.mark.parametrize("reflect_between", [False, True])
async def test_a_rename_and_a_merged_reuse_arriving_together_send_the_original_revision_to_the_rename(db, reflect_between):
    """사용자 결정 12-04 「판이 만들어진 때로 가른다」 ① — 과제 A → B 이름 바뀜과 A 를 다시 쓴 행의 합침(A → C)이 반영 한 번 사이에 함께
    오면(반영이 미뤄졌거나 깨졌거나 오래 안 받았다) 원래 A 의 판 · 별칭(이름 바뀜을 처음 받기 전에 생김)은 B 로 간다. 예전엔 합친 재사용이
    이름 바뀜을 가려 그 판이 「합친 과제 A → C」 로 떴고 관리자 옮기기가 C 로 보냈다(고침 커밋 적대 검토 12-04 RVX10). 반영이 그 사이에
    돌았던 꼴도 같다."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    word = f"에이-{t}"
    try:
        await _task(db, a)
        await _task(db, c)
        rep1 = _report(project=a, code="dv1")
        await _rev(db, rep1, a, "dv1")                                          # 원래 A 의 판(사람 확정)
        assert (await onto.confirm_alias(db, alias=word, key=a, by="kim@x"))["ok"]    # 원래 A 를 가리키는 별칭
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        if reflect_between:
            await onto.reflect_after_sync(db)
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": c, "updated_at": "T4"})
        got = await onto.reflect_after_sync(db)
        assert await _on(db, rep1.id) == [f"{b}@dv1"], ("원래 A 의 판을 이름 바뀜 쪽으로 옮기지 않았다", got)
        assert await _alias_key(db, word) == b, "원래 A 를 가리키던 별칭을 이름 바뀜 쪽으로 옮기지 않았다"
        assert a not in [m["key"] for m in await onto.merged_tasks(db)], "원래 A 의 것을 「합친 과제」 로 알렸다"
        moved = await onto.move_merged_task(db, a, by="admin")
        assert await _on(db, rep1.id) == [f"{b}@dv1"], ("관리자 옮기기가 원래 A 의 판을 합친 곳으로 보냈다", moved)
        assert await _alias_key(db, word) == b, moved
    finally:
        await db.rollback()


@pytest.mark.parametrize("blip", ["hidden", "deprecated", "deleted"])
async def test_a_revision_made_in_the_reuse_period_stays_when_the_reuse_blinks(db, blip):
    """사용자 결정 12-04 ② — 허브가 A → B 로 바꾼 뒤 A 를 다시 쓰고 사람이 리포트를 A@dv2 에 확정했다(재사용 기간의 판 · 별칭). 그 재사용이
    받기 한 번 동안 안 보이거나(hidden) 그만 쓰거나(deprecated) 그냥 지워져도 반영은 그것을 B 로 옮기지 않는다. 예전엔 그 받기의 반영이
    가림이 풀린 이름 바뀜을 따라 사람 확정을 B@dv2 로 옮겼고 재사용이 되돌아와도 돌아오지 않았다(RVX6 — 13e 는 이제 새로 A 로 들어오는
    리포트에만 남는다). 재사용이 그 뒤 합쳐지면 「합친 과제 A → C」 로 알리고 관리자 옮기기가 그 판 · 별칭을 C 로 보낸다."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    word = f"재에이-{t}"
    try:
        await _task(db, a)
        rep1 = _report(project=a, code="dv1")
        await _rev(db, rep1, a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)                                       # A@dv1 → B@dv1
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})      # 허브가 A 를 다시 쓴다
        rep2 = _report(project=a, code="dv2")
        k2 = await _rev(db, rep2, a, "dv2")                                     # 재사용 A 의 판(사람 확정)
        assert (await onto.confirm_alias(db, alias=word, key=a, by="kim@x"))["ok"]    # 재사용 A 를 가리키는 별칭
        await _task(db, c)
        if blip == "hidden":
            await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": a, "hidden": True, "updated_at": "T4"}])
        else:
            await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T4",
                                            **({"status": "deprecated"} if blip == "deprecated" else {"deleted": True})})
        during = await onto.reflect_after_sync(db)
        assert await _on(db, rep2.id) == [k2] and await _rev_obj(db, f"{b}@dv2") is None, \
            (f"재사용이 {blip} 인 받기에 재사용 기간의 판을 B 로 옮겼다", during)
        assert await _alias_key(db, word) == a, f"재사용이 {blip} 인 받기에 재사용 A 의 별칭을 B 로 옮겼다"
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": c, "updated_at": "T5"})
        await onto.reflect_after_sync(db)
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and (waiting[0]["revisions"], waiting[0]["aliases"], waiting[0]["into"]) == ([k2], 1, c), waiting
        assert (await onto.move_merged_task(db, a, by="admin"))["ok"]
        assert (await _on(db, rep2.id), await _on(db, rep1.id)) == ([f"{c}@dv2"], [f"{b}@dv1"])
        assert await _alias_key(db, word) == c
    finally:
        await db.rollback()


async def test_the_merged_task_list_and_move_take_only_what_the_reuse_made(db):
    """사용자 결정 12-04 — 합친 과제 알림 · 옮기기도 반영과 같은 규칙이다. 원래 A 의 판(이름 바뀜을 처음 받기 전에 생김)이 아직 옮겨지지
    않았는데(반영이 미뤄졌다) 다시 쓴 A 가 합쳐지면, 목록은 재사용이 만든 판만 「A → C」 로 세고 관리자 옮기기도 그것만 C 로 보낸다. 원래 판은
    다음 반영이 B 로 옮긴다. 예전엔 목록이 둘 다 세고 옮기기가 둘 다 C 로 보냈다."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        await _task(db, c)
        rep1 = _report(project=a, code="dv1")
        await _rev(db, rep1, a, "dv1")                                          # 원래 A 의 판
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})      # 반영 전에 다시 쓴다
        rep2 = _report(project=a, code="dv2")
        k2 = await _rev(db, rep2, a, "dv2")                                     # 재사용 A 의 판
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": c, "updated_at": "T4"})
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and waiting[0]["revisions"] == [k2], ("합친 과제 목록이 원래 A 의 판까지 셌다", waiting)
        assert await onto._revisions_of_merged_tasks(db, [f"{a}@dv1", k2]) == {k2}, "자동 잇기가 원래 판을 합친 과제의 판으로 읽는다"
        got = await onto.move_merged_task(db, a, by="admin")
        assert got["ok"] and got["revisions"] == 1, got
        assert (await _on(db, rep1.id), await _on(db, rep2.id)) == ([f"{a}@dv1"], [f"{c}@dv2"]), "원래 A 의 판을 합친 곳으로 보냈다"
        await onto.reflect_after_sync(db)                                       # 다음 반영 — 원래 판은 이름 바뀜 쪽으로
        assert (await _on(db, rep1.id), await _on(db, rep2.id)) == ([f"{b}@dv1"], [f"{c}@dv2"])
    finally:
        await db.rollback()


async def test_a_chained_rename_keeps_the_first_time_of_the_old_key(db):
    """사용자 결정 12-04 — A → B → C 로 이어 바뀌면 A 의 「처음 받은 때」 는 A → B 를 받은 때 그대로다(같은 것이 이어 바뀌었다). 그 사이 허브가
    A 를 다시 써 생긴 판은 C 로 가지 않고, 원래 A 의 판(반영 전)은 C 로 간다. 예전엔 층 1 이 다시 쓴 A 의 거울 행을 C 로 옮겨(옛 식별자
    목록에 A 가 있다) 가림이 풀렸고 두 판이 다 C 로 갔다."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        rep1 = _report(project=a, code="dv1")
        await _rev(db, rep1, a, "dv1")                                          # 원래 A 의 판
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3"})      # 반영 전에 다시 쓴다
        rep2 = _report(project=a, code="dv2")
        k2 = await _rev(db, rep2, a, "dv2")                                     # 재사용 A 의 판
        await _hub(db, onto.TYPE_TASK, {"key": c, "renamed_from": b, "previous_keys": [a, b], "updated_at": "T4"})
        got = await onto.reflect_after_sync(db)
        assert (await _on(db, rep1.id), await _on(db, rep2.id)) == ([f"{c}@dv1"], [k2]), got
    finally:
        await db.rollback()


async def test_a_name_that_comes_back_counts_from_its_return(db):
    """사용자 결정 12-04 — 이름이 갔다가 돌아오면(A → B → A) B → A 의 처음 받은 때로 센다. 돌아오기 전에 B 로 있던 판(원래 A 의 판)은 A 로
    돌아오고, 그 뒤 허브가 B 를 다시 써 생긴 판은 B 에 남는다(재사용이 잠깐 안 보여도)."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        rep1 = _report(project=a, code="dv1")
        await _rev(db, rep1, a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        assert await _on(db, rep1.id) == [f"{b}@dv1"]
        await _hub(db, onto.TYPE_TASK, {"key": a, "renamed_from": b, "previous_keys": [b], "updated_at": "T3"})
        await onto.reflect_after_sync(db)
        assert await _on(db, rep1.id) == [f"{a}@dv1"], "돌아온 이름으로 원래 판을 옮기지 않았다"
        await _hub(db, onto.TYPE_TASK, {"key": b, "label": f"다시 쓴 {b}", "updated_at": "T4"})      # 허브가 B 를 다시 쓴다
        rep2 = _report(project=b, code="pv1")
        k5 = await _rev(db, rep2, b, "pv1")
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": b, "hidden": True, "updated_at": "T5"}])
        await onto.reflect_after_sync(db)
        assert (await _on(db, rep1.id), await _on(db, rep2.id)) == ([f"{a}@dv1"], [k5]), "다시 쓴 B 의 판을 A 로 옮겼다"
    finally:
        await db.rollback()


@pytest.mark.parametrize("reuse", ["none", "deprecated", "live"])
async def test_a_revision_made_on_a_name_that_resolves_to_the_rename_follows_it(db, reuse):
    """사용자 결정 12-04 의 고른 읽기 — 「그 뒤(재사용 기간)에 만들어진 A 판은 재사용 A 의 것」 은 재사용이 그 이름을 가릴 때(살아 있는 ·
    합쳐진 · 옮겨진 재사용)의 판이다. 이름 바뀜을 받은 뒤라도 그 이름이 바뀐 이름으로 풀리던 때(다시 쓴 행이 없거나 그만 썼거나 지웠다) 옛
    이름으로 생긴 판(기능이 꺼진 박스의 글자 그대로 잇기 · 이름 바뀜을 받는 트랜잭션이 굳기 전에 옛 이름을 풀어 둔 확정)은 이름 바뀜의 것 —
    다음 반영이 B 로 옮긴다(옛 이름으로 붙인 별칭이 따라가는 10-30 · F-05 와 같다)."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        if reuse != "none":
            await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"다시 쓴 {a}", "updated_at": "T3",
                                            **({"status": "deprecated"} if reuse == "deprecated" else {})})
        rep = _report(project=a, code="dv3")
        got = await _machine(db, rep, a, "dv3")                                 # 글자 그대로 — 옛 이름 A 로 판을 만든다
        assert got["ok"] and got["key"] == f"{a}@dv3", got
        await onto.reflect_after_sync(db)
        want = f"{a}@dv3" if reuse == "live" else f"{b}@dv3"
        assert await _on(db, rep.id) == [want], (reuse, await _on(db, rep.id))
    finally:
        await db.rollback()


@pytest.mark.parametrize("order", ["old_first", "taker_first"])
async def test_another_task_taking_the_old_name_leaves_the_original_revisions_to_the_rename(db, order):
    """사용자 결정 12-04 「짝 지우기를 좁힌다」 — 허브가 과제 A 를 B 로 바꾸고 반영 전에 다른 과제 X 를 A 로 바꾸면 원래 A 의 판(이름 바뀜을
    처음 받기 전에 생김)은 B 로, X 의 판은 A 로 간다. 예전엔 X → A 를 받을 때 A → B 짝이 지워져 원래 A 의 판이 A 에 남았고 X 의 판이 그
    판에 접혔다. 반영은 이름 바뀜을 받은 차례로 옮긴다 — key 차례로 돌면 X 가 A 보다 앞일 때(`taker_first`) X 의 판이 원래 A 의 판에 접혀
    함께 B 로 갔다."""
    t = _tag()
    a, x = (f"L2A-{t}", f"L2X-{t}") if order == "old_first" else (f"L2Y-{t}", f"L2C-{t}")
    b = f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, x)
        rep1 = _report(project=a, code="dv1")
        await _rev(db, rep1, a, "dv1")                                          # 원래 A 의 판
        rep2 = _report(project=x, code="dv1")
        await _rev(db, rep2, x, "dv1")                                          # X 의 판
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": f"X 였던 {x}", "renamed_from": x, "previous_keys": [x],
                                        "updated_at": "T3"})
        got = await onto.reflect_after_sync(db)
        assert (await _on(db, rep1.id), await _on(db, rep2.id)) == ([f"{b}@dv1"], [f"{a}@dv1"]), got
    finally:
        await db.rollback()



@pytest.mark.parametrize("codes", ["same", "diff"])
async def test_the_taker_arriving_first_in_one_receipt_keeps_each_side(db, codes):
    """A → B 뒤 X → A 를 **한 받기**에 [A(옛 X), B(옛 A)] 차례로 받는다(허브가 그 뒤 B 를 또 고쳤다 — 처음 받기 · 처음부터 받기 · 받기 주기 안에
    둘 다 일어난 꼴). 원래 A 의 판 · 별칭은 B 로, X 의 판 · 별칭은 A 로 간다(13절). 층 1 이 허브에서 먼저 일어난 A → B 를 먼저 맞추고 짝도
    먼저 적어(사용자 결정 12-05 D1) 반영이 받은 차례로 옮긴다. 예전엔 X → A 가 먼저 돌아 X 의 판이 원래 A 의 판에 접히거나(same) 함께 B 로
    갔다(적대 검토 RVQ1 q11)."""
    t = _tag()
    a, b, x = f"QA-{t}", f"QB-{t}", f"QX-{t}"
    wa, wx = f"wa {t}", f"wx {t}"
    cx = "dv1" if codes == "same" else "pv1"
    try:
        await _task(db, a)
        await _task(db, x)
        r1, r2 = _report(project=a, code="dv1"), _report(project=x, code=cx)
        await _rev(db, r1, a, "dv1")
        await _rev(db, r2, x, cx)
        assert (await onto.confirm_alias(db, alias=wa, key=a, by="t@x"))["ok"]
        assert (await onto.confirm_alias(db, alias=wx, key=x, by="t@x"))["ok"]
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"},
                   {"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T4"})
        got = await onto.reflect_after_sync(db)
        assert (await _on(db, r1.id), await _on(db, r2.id)) == ([f"{b}@dv1"], [f"{a}@{cx}"]), got
        assert (await _alias_key(db, wa), await _alias_key(db, wx)) == (b, a)
        assert await onto.current_key(db, onto.TYPE_TASK, x) == a
    finally:
        await db.rollback()


async def test_a_full_pull_received_again_leaves_a_reuse_period_revision_where_it_is(db):
    """A → B · X → A 를 받고 반영한 뒤 허브가 X 를 다시 쓰고 사람이 재사용 X 로 판을 확정한다. 그 뒤 처음부터 받기가 [B · A · X] 를 다시
    보내도 달라진 것이 없다 — 재사용 X 의 판은 X 에 남는다(11절). 층 1 이 이미 받은 사실로 짝을 다시 세지 않는다(사용자 결정 12-05 D1). 예전엔
    X → A 의 처음 받은 때를 다시 세어 그 판이 A 로 끌려갔다(RVQ1 p02). 늦게 들어온 리포트의 X 도 A 로 풀린다(p01)."""
    t = _tag()
    a, b, x = f"PA-{t}", f"PB-{t}", f"PX-{t}"
    try:
        await _task(db, a)
        await _task(db, x)
        r_x = _report(project=x, code="dv1")
        await _rev(db, r_x, x, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"})
        await onto.reflect_after_sync(db)
        assert await _on(db, r_x.id) == [f"{a}@dv1"]
        await _hub(db, onto.TYPE_TASK, {"key": x, "label": f"과제 {x}", "updated_at": "T4"})
        r_new = _report(project=x, code="pv1")
        k_new = await _rev(db, r_new, x, "pv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"},
                   {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"},
                   {"key": x, "label": f"과제 {x}", "updated_at": "T4"})
        got = await onto.reflect_after_sync(db)
        assert await _on(db, r_new.id) == [k_new], ("재사용 X 의 판을 A 로 옮겼다", got)
        await _hub(db, onto.TYPE_TASK, {"key": b, "label": "이름표만 고침", "renamed_from": a, "previous_keys": [a], "updated_at": "T5"})
        assert await onto.current_key(db, onto.TYPE_TASK, x) == x, "다시 쓴 X 는 X 로 풀린다"
        assert (await onto.renames(db, onto.TYPE_TASK, [x]))[x][0] == a, "B 를 다시 받자 X → A 짝이 X → B 로 바뀌었다"
    finally:
        await db.rollback()



@pytest.mark.parametrize("when", ["before", "window", "window_late_commit"])
async def test_a_revision_and_an_alias_confirmed_while_the_receive_is_open_follow_the_rename(db, when):
    """과제 A → B. 받기(세션 s1)가 짝을 찍고 아직 굳기 전, 사용자(세션 s2)가 옛 key A 로 판과 별칭을 확정한다 — 그 눈에는 A 가 아직 살아 있고
    짝도 안 보인다(`window` 는 받기보다 먼저 굳힘 · `window_late_commit` 는 받기가 굳은 뒤 굳힘 · `before` 는 대조). 다시 쓴 A 가 없으니 셋
    다 B 로 간다(읽기 ⓑ). 받기가 굳기 바로 앞에 짝의 처음 받은 때를 다시 찍어 다음 반영이 옮긴다(적대 검토 RVQ3 · 권고 (가)). 예전엔 그
    판 · 별칭이 처음 받은 때보다 뒤로 찍혀 영영 A 에 남았다."""
    from app.database import SessionLocal
    t = _tag()
    a, b, word = f"WA-{t}", f"WB-{t}", f"ww {t}"
    rep = _report(project=a, code="dv1")
    s1, s2 = SessionLocal(), SessionLocal()
    try:
        await _task(db, a)
        await db.commit()

        async def confirm():
            await _rev(s2, rep, a, "dv1")
            assert (await onto.confirm_alias(s2, alias=word, key=a, by="t@x"))["ok"]

        if when == "before":
            await confirm()
            await s2.commit()
        await _hub(s1, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        if when != "before":
            await asyncio.wait_for(confirm(), 8)
            if when == "window":
                await s2.commit()
        await onto.reflect_after_sync(s1)
        await s1.commit()
        if when == "window_late_commit":
            await s2.commit()
        for n in (2, 3):                      # 그 뒤의 받기 둘(B 를 그대로 다시 받는다)
            async with SessionLocal() as s:
                await _hub(s, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": f"T{n + 1}"})
                await onto.reflect_after_sync(s)
                await s.commit()
        async with SessionLocal() as s:
            assert (await _on(s, rep.id), await _alias_key(s, word)) == ([f"{b}@dv1"], b), when
    finally:
        for s in (s1, s2):
            await s.rollback()
            await s.close()
        await db.rollback()
        async with SessionLocal() as s:
            await s.execute(delete(OntoRelation).where(or_(OntoRelation.dst_key.like(f"%{t}%"), OntoRelation.src_key == rep.id)))
            await s.execute(delete(OntoAlias).where(OntoAlias.alias == word))
            await s.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.like(f"%{t}%")))
            await s.execute(delete(OntoObject).where(OntoObject.key.like(f"%{t}%")))
            await s.commit()



@pytest.mark.parametrize("when", ["between_pages", "before_pages", "same_transaction"])
async def test_a_revision_named_after_the_reuse_page_settled_stays_with_the_reuse(db, when):
    """쪽 경계 꼴 — 쪽마다 굳히는 받기의 앞 쪽에 다시 쓴 A(원래 A 의 행을 덮는다), 뒤 쪽에 B(옛 A). 두 쪽의 굳힘 사이에(`between_pages`) 사람이
    A 로 정한 판 · 별칭은 그때 거울의 A 가 이미 다시 쓴 A 라 그것의 것으로 남는다 — 짝 A → B 의 처음 받은 때를 다시 쓴 A 가 원래 A 의 행을 덮은
    때(앞 쪽이 굳은 때)로 두므로 반영이 그 뒤의 것을 옮기지 않는다(사용자 결정 12-12 Q3 W3 「반영이 다시 쓴 A 가 거울에 굳은 때를 견주어 그 뒤에
    정한 판은 A 에 남긴다」 — 예전엔 뒤 쪽의 짝이 그때를 받은 때로 찍어 B 로 옮겼다). 대조 — 앞 쪽 전에 정한 것(`before_pages`)은 원래 A 의
    것이라 B 로 가고, 두 쪽을 한 트랜잭션에서 받는 동안(`same_transaction` — 다시 쓴 A 가 아직 남에게 안 보인다) 정한 것은 원래 A 를 보고 정한
    것이라 B 로 간다(굳을 때 다시 찍기 — RVQ3)."""
    from app.database import SessionLocal
    t = _tag()
    a, b, word = f"WA-{t}", f"WB-{t}", f"ww {t}"
    rep = _report(project=a, code="dv1")

    async def decide():
        async with SessionLocal() as s:
            await _rev(s, rep, a, "dv1")
            assert (await onto.confirm_alias(s, alias=word, key=a, by="t@x"))["ok"]
            await s.commit()

    try:
        await _task(db, a)
        await db.commit()
        if when == "before_pages":
            await decide()
        async with SessionLocal() as pull:
            got: dict = {}
            await sp_core.save_rows(pull, onto.TYPE_TASK, [{"key": a, "label": "다시 쓴 A", "status": "active",
                                                            "updated_at": "2026-12-04T02:00:00Z"}], got=got)
            if when != "same_transaction":
                await pull.commit()                             # 앞 쪽 굳힘 — 이제 거울의 A 는 다시 쓴 A 다
            got[a] = []
            if when != "before_pages":
                await decide()                                  # 창 — 사람이 A 로 판 · 별칭을 정한다
            await sp_core.save_rows(pull, onto.TYPE_TASK, [{"key": b, "label": "원래 A", "status": "active",
                                                            "updated_at": "2026-12-04T03:00:00Z", "renamed_from": a,
                                                            "previous_keys": [a]}], got=got)
            await pull.commit()                                 # 뒤 쪽 굳힘
        async with SessionLocal() as s:
            await onto.reflect_after_sync(s)
            await s.commit()
        want = a if when == "between_pages" else b
        async with SessionLocal() as s:
            assert (await _on(s, rep.id), await _alias_key(s, word)) == ([f"{want}@dv1"], want), when
    finally:
        await db.rollback()
        async with SessionLocal() as s:
            await s.execute(delete(OntoRelation).where(or_(OntoRelation.dst_key.like(f"%{t}%"), OntoRelation.src_key == rep.id)))
            await s.execute(delete(OntoAlias).where(OntoAlias.alias == word))
            await s.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.like(f"%{t}%")))
            await s.execute(delete(OntoObject).where(OntoObject.key.like(f"%{t}%")))
            await s.commit()


async def _forget_tag(t: str, rid: str, word: str) -> None:
    """커밋한 시험의 자취(선 · 별칭 · 짝 · 객체)를 치운다."""
    from app.database import SessionLocal
    async with SessionLocal() as s:
        await s.execute(delete(OntoRelation).where(or_(OntoRelation.dst_key.like(f"%{t}%"), OntoRelation.src_key == rid)))
        await s.execute(delete(OntoAlias).where(OntoAlias.alias == word))
        await s.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.like(f"%{t}%")))
        await s.execute(delete(OntoObject).where(OntoObject.key.like(f"%{t}%")))
        await s.commit()


@pytest.mark.parametrize("when", ["inside_window", "after_commit"])
@pytest.mark.parametrize("reuse", ["new_object", "rename_into"])
async def test_what_was_decided_before_the_reuse_page_committed_follows_the_rename(db, reuse, when):
    """쪽 경계 꼴의 창 — 앞 쪽에 다시 쓴 A 를 맞춘 뒤 그 쪽이 **굳기 전에**(`inside_window`) 사람이 A 로 정한 판 · 별칭은 그때 남의 눈에
    거울이 아직 원래 A 라 원래 A 의 것이다. 짝 A → B 의 처음 받은 때를 그 쪽(트랜잭션)이 굳은 때로 두므로 반영이 B 로 옮긴다(사용자 결정
    12-13 D-1 「… ② 로만 남긴 옛 행을 앞선 트랜잭션이 덮었으면 그 트랜잭션이 굳은 때를 짝의 처음 받은 때로 찍는다」 — 예전엔 그 쪽을 맞춘
    때로 찍어 창 안의 것이 다시 쓴 A 에 남았다 · 적대 검토 rvpy10 F3). 굳은 뒤(`after_commit`)의 것은 다시 쓴 A 의 것으로 남는다. 다시 쓴 A 가
    다른 것이 A 로 이름을 바꾼 것이면(`rename_into` — X: XO → A) D1 「앞 짝 바로 앞」 이 먼저 서고 같은 곳으로 간다."""
    from app.database import SessionLocal
    t = _tag()
    a, b, xo, word = f"WA-{t}", f"WB-{t}", f"WX-{t}", f"ww {t}"
    rep = _report(project=a, code="dv1")

    async def decide():
        async with SessionLocal() as s:
            await _rev(s, rep, a, "dv1")
            assert (await onto.confirm_alias(s, alias=word, key=a, by="t@x"))["ok"]
            await s.commit()

    reuse_row = {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "2026-12-04T02:00:00Z"}
    if reuse == "rename_into":
        reuse_row.update(label="X 였던 것", renamed_from=xo, previous_keys=[xo])
    try:
        await _task(db, a)
        if reuse == "rename_into":
            await _task(db, xo)
        await db.commit()
        async with SessionLocal() as pull:
            got: dict = {}
            await sp_core.save_rows(pull, onto.TYPE_TASK, [reuse_row], got=got)
            got[a] = sp_core._old_keys(reuse_row)
            if when == "inside_window":
                await decide()                                  # 창 — 앞 쪽을 맞춘 뒤 · 그 쪽이 굳기 전
            await pull.commit()                                 # 앞 쪽 굳힘 — 이제 남의 눈에도 거울의 A 는 다시 쓴 A 다
            if when == "after_commit":
                await decide()
            await sp_core.save_rows(pull, onto.TYPE_TASK, [{"key": b, "label": "원래 A", "status": "active",
                                                            "updated_at": "2026-12-04T03:00:00Z", "renamed_from": a,
                                                            "previous_keys": [a]}], got=got)
            await pull.commit()                                 # 뒤 쪽 굳힘
        async with SessionLocal() as s:
            await onto.reflect_after_sync(s)
            await s.commit()
        want = b if when == "inside_window" else a
        async with SessionLocal() as s:
            assert (await _on(s, rep.id), await _alias_key(s, word)) == ([f"{want}@dv1"], want), (reuse, when)
    finally:
        await db.rollback()
        await _forget_tag(t, rep.id, word)


@pytest.mark.parametrize("x_form", ["alive", "dead", "hidden"])
async def test_the_same_transaction_is_told_by_what_it_wrote_not_by_the_clock(db, x_form):
    """한 트랜잭션에 [다시 쓴 A(X)] · [B(옛 A)] — 같은 트랜잭션에서 덮었으니 짝은 예전대로 굳을 때 다시 찍히고(RVQ3) 그 사이 남이 A 로 정한
    판 · 별칭은 B 로 간다. 같은 트랜잭션인지를 그 트랜잭션이 맞춘 key 의 기록으로 가린다(사용자 결정 12-13 D-1 「같은 트랜잭션 판정도 그
    기록으로 한다」 — 예전엔 `synced_at < now()` 로 가려, 산 행이 없는 묶음(무덤 · 숨김)이 `synced_at` 을 그 트랜잭션의 첫 문장보다 먼저 찍어
    앞선 트랜잭션으로 읽혔다 · 적대 검토 rvpy10 F2). 산 X 는 대조(예전에도 맞았다)."""
    from app.database import SessionLocal
    t = _tag()
    a, b, word = f"WA-{t}", f"WB-{t}", f"ww {t}"
    rep = _report(project=a, code="dv1")
    xrow = {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "2026-12-04T02:00:00Z"}
    if x_form == "dead":
        xrow["deleted"] = True
    if x_form == "hidden":
        xrow = {"key": a, "hidden": True, "deleted": True, "updated_at": "2026-12-04T02:00:00Z"}
    try:
        await _task(db, a)
        await db.commit()
        async with SessionLocal() as pull:                      # 새 세션 — X 묶음이 이 트랜잭션의 첫 DB 일이다
            got: dict = {}
            await sp_core.save_rows(pull, onto.TYPE_TASK, [xrow], got=got)
            got[a] = []
            async with SessionLocal() as s:                     # 같은 트랜잭션 안 — 남의 눈엔 거울이 아직 원래 A
                await _rev(s, rep, a, "dv1")
                assert (await onto.confirm_alias(s, alias=word, key=a, by="t@x"))["ok"]
                await s.commit()
            await sp_core.save_rows(pull, onto.TYPE_TASK, [{"key": b, "label": "원래 A", "status": "active",
                                                            "updated_at": "2026-12-04T03:00:00Z", "renamed_from": a,
                                                            "previous_keys": [a]}], got=got)
            await pull.commit()
        async with SessionLocal() as s:
            await onto.reflect_after_sync(s)
            await s.commit()
        async with SessionLocal() as s:
            assert (await _on(s, rep.id), await _alias_key(s, word)) == ([f"{b}@dv1"], b), x_form
    finally:
        await db.rollback()
        await _forget_tag(t, rep.id, word)


class _QuietHub:
    """허브를 부르는 척만 하는 손님(받기 `sync_all` 을 바꾼 시험용) — 부를 때마다 `_CommitBeforeCall` 이 먼저 커밋한다."""
    page_size = 100

    async def catalog(self) -> dict:
        return {"ok": True, "body": {}}

    async def get(self, path: str, params=None) -> dict:
        return {"ok": True, "body": {"items": [], "next": None}}


def _sync_on(monkeypatch) -> None:
    """`plm_sync.sync_once` 가 돌게 설정 셋을 채우고, 받기 뒤 잇기는 아무 리포트도 잇지 않게 한다(공유 DB 의 남의 리포트)."""
    from app.config import settings
    monkeypatch.setattr(settings, "sp_core_url", "http://hub.test/api")
    monkeypatch.setattr(settings, "sp_core_token", "tok")
    monkeypatch.setattr(settings, "sp_core_sync_sec", 600)
    real = onto.auto_link_tasks

    async def none(db_, *, report_ids=None):
        return await real(db_, report_ids=[])

    monkeypatch.setattr(onto, "auto_link_tasks", none)


def _pages_as_sync_all(type_slug: str, pages: list[list[dict]], *, call_after: bool):
    """받기(`sync_all`) 대신 — 부를 때마다 한 쪽을 실제 수신부(층 1)로 받는다. 정의 · 정리(처음부터 받기)는 하지 않는다 — 공유 DB 의 남의 거울
    행을 건드리지 않게. `call_after` 면 그 쪽 뒤에 허브를 한 번 더 부른다(다음 타입 · 선 흐름 — 그 앞에서 커밋한다)."""
    async def fake(db_, client, **kw) -> dict:
        rows = pages.pop(0) if pages else []
        if rows:
            await sp_core.save_rows(db_, type_slug, [{"status": "active", "updated_at": "T1", **r} for r in rows])
        if call_after:
            await client.get("/core/next_type")
        return {"ok": True, "result": "ok", "types": {type_slug: {"rows": len(rows)}}, "relations": {}, "problems": [],
                "notes": []}

    return fake


@pytest.mark.parametrize("after", ["nothing", "another_call"])
async def test_the_reflect_runs_after_the_receive_commits_so_a_taker_of_the_old_name_is_not_dragged_later(
        db, monkeypatch, own_sync_lock, after):
    """받기 한 번의 마지막 쪽에 [B(옛 A) · A(옛 X)] — 원래 A 의 판은 B 로, X 의 판 · 별칭은 A 로 옮긴다(사용자 결정 12-05 D1). 굳기 바로 앞의
    다시 찍기(RVQ3)가 짝의 처음 받은 때를 굳는 때로 늦추므로 반영은 받은 것이 **굳은 뒤에** 돈다 — 예전엔 그 쪽 뒤에 허브를 더 부르지 않으면
    (`nothing` — 과제가 받는 타입의 마지막이고 선 흐름이 없다) 받기 · 반영 · 굳기가 한 트랜잭션이라, 반영이 X 의 것을 A 로 놓은 때가 늦춘 짝
    A → B 보다 앞이 되어 다음 받기의 반영이 그것을 B 로 끌고 가 원래 A 의 판에 접었다(결과 ok · 알림 없음 — 적대 검토 Z1). 허브를 한 번 더
    부르는 꼴(`another_call` — 그 앞에서 커밋한다)은 예전에도 맞았다(대조)."""
    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    a, b, x, word = f"ZA-{t}", f"ZB-{t}", f"ZX-{t}", f"zw {t}"
    r1, r2 = _report(project=a, code="dv1"), _report(project=x, code="dv1")
    runs: list[int] = []
    try:
        await _task(db, a)
        await _task(db, x)
        await _rev(db, r1, a, "dv1")
        await _rev(db, r2, x, "dv1")
        assert (await onto.confirm_alias(db, alias=word, key=x, by="t@x"))["ok"]
        await db.commit()
        pages = [[{"key": b, "label": "원래 A", "renamed_from": a, "previous_keys": [a], "updated_at": "T2"},
                  {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"}]]
        monkeypatch.setattr(plm_sync, "sync_all", _pages_as_sync_all(onto.TYPE_TASK, pages, call_after=after == "another_call"))
        for n in (1, 2, 3):                   # 이름 바뀜을 받는 받기 · 그 뒤 빈 받기 둘
            got = await plm_sync.sync_once(client=_QuietHub())
            runs.append(got.get("run_id"))
            assert got["result"] == "ok" and not (got.get("reflected") or {}).get("collapsed"), (n, got)
            async with SessionLocal() as s:
                assert (await _on(s, r1.id), await _on(s, r2.id), await _alias_key(s, word)) == \
                    ([f"{b}@dv1"], [f"{a}@dv1"], a), (n, "X 의 판 · 별칭이 원래 A 의 이름 바뀜을 따라 B 로 끌려갔다")
    finally:
        await db.rollback()
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.execute(delete(OntoRelation).where(or_(OntoRelation.dst_key.like(f"%{t}%"),
                                                           OntoRelation.src_key.in_([r1.id, r2.id]))))
            await s.execute(delete(OntoAlias).where(OntoAlias.alias == word))
            await s.execute(delete(OntoPreviousKey).where(OntoPreviousKey.old_key.like(f"%{t}%")))
            await s.execute(delete(OntoObject).where(OntoObject.key.like(f"%{t}%")))
            await s.commit()



def _receive_pages(type_slug: str, script: list, *, before_call=None):
    """받기(`sync_all`) 대신 — 실제 객체 흐름(`sp_core._pull_type`)으로 `script` 를 차례로 받는다(한 칸이 허브 답 하나 — 행 목록이면 한 쪽,
    "lost" 면 커서를 못 읽었다는 답). 허브를 부를 때마다 `sync_once` 의 `_CommitBeforeCall` 이 먼저 커밋한다(쪽마다 굳힘). 기준 시각을 주어
    증분으로만 받으므로 정리(처음부터 받기)는 돌지 않는다 — 공유 DB 의 남의 거울 행을 건드리지 않게. `before_call(i)` 는 둘째 부름부터 그
    부름 바로 앞(앞 쪽이 굳기 전)에 부른다."""
    async def fake(db_, client, **kw) -> dict:
        calls = [0]

        class Paged:
            page_size = 500

            async def get(self, path, params=None):
                i = calls[0]
                calls[0] += 1
                if i and before_call is not None:
                    await before_call(i)
                await client.get(path, params)                  # 앞에서 커밋한다(`_CommitBeforeCall`) — 답은 쓰지 않는다
                if script[i] == "lost":
                    return {"ok": False, "error": "cursor_lost", "detail": "시험"}
                more = i + 1 < len(script)
                return {"ok": True, "body": {"items": script[i], "next": f"c{i + 1}" if more else None,
                                             "as_of": None if more else "S1"}}

        counts, _, _ = await sp_core._pull_type(db_, Paged(), type_slug, "2026-11-30T00:00:00.000000Z", allow_shrink=False)
        return {"ok": True, "result": "ok", "types": {type_slug: counts}, "relations": {}, "problems": [], "notes": []}

    return fake


@pytest.mark.parametrize("shape", ["window_end", "after_the_reuse_settled", "resent_reuse", "restarted", "dead_first",
                                   "hidden_first", "own_row_first"])
async def test_a_real_receive_stamps_the_rename_when_the_reuse_settled(db, monkeypatch, own_sync_lock, shape):
    """실제 받기(`sync_once` — 쪽마다 굳힘)의 운영 길에서 짝 A → B 의 처음 받은 때는 다시 쓴 A 를 맞춘 앞선 트랜잭션이 **굳은 때**이고(사용자 결정
    12-13 D-1), 사람이 A 로 정한 판은 그때보다 앞이면 원래 A 의 것(B 로) · 뒤면 다시 쓴 A 의 것(A 에)이다.
    - `window_end` — [다시 쓴 A] | [B(옛 A)] · 앞 쪽이 굳기 바로 앞에 정함 → B(예전엔 맞춘 때로 찍어 A — 적대 검토 rvpy10 F3).
    - `after_the_reuse_settled` — [다시 쓴 A 무덤] | [곁 행] | [B(옛 A)] · 무덤이 굳은 뒤 정함 → A(무덤 · 숨김 묶음도 맞춘 key 로 적는다).
    - `resent_reuse` — [다시 쓴 A] | [다시 쓴 A 또 고침] | [B(옛 A)] · 첫 쪽이 굳은 뒤 정함 → A(그 key 를 처음 맞춰 굳은 때).
    - `restarted` — [원래 A] | 커서 잃음 → 처음부터 [다시 쓴 A] | [B(옛 A)] · 다시 받은 쪽이 굳기 앞에 정함 → B(기록은 「이번 받기」 와 같이
      다시 시작한 데서부터 — 앞 판의 원래 A 를 맞춘 때가 아니다).
    - `dead_first` · `hidden_first` — 한 쪽에 [X 무덤 · 숨김(A), B(옛 A)] · X 를 맞춘 뒤 B 앞(같은 트랜잭션)에 정함 → B(예전엔 `synced_at <
      now()` 가 앞선 트랜잭션으로 읽어 A — 적대 검토 rvpy10 F2).
    - `own_row_first` — 알려진 한계(키트 알림 글 §5-2 (바)) — [원래 A 고침] | [곁 행] | [B(옛 A) — 받기 도중 이름이 바뀜] · 첫 쪽이 굳은 뒤 정함 → A. 앞
      쪽이 맞춘 것은 다시 쓴 객체가 아니라 원래 것 자신인데 봉투로는 못 가려 ② 로 남기고 그 굳은 때로 찍는다 — 그 판은 남은 산 A 에 남는다."""
    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    a, b = f"WA-{t}", f"WB-{t}"
    rep = _report(project=a, code="dv1")
    decided: list[str] = []

    async def decide():
        if not decided:
            decided.append(shape)
            async with SessionLocal() as s:
                await _rev(s, rep, a, "dv1")
                await s.commit()

    x = {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "T2"}
    tail = {"key": b, "label": "원래 A", "status": "active", "updated_at": "T4", "renamed_from": a, "previous_keys": [a]}
    script, at_call, want = {
        "window_end": ([[x], [tail]], 1, b),
        "after_the_reuse_settled": ([[{**x, "deleted": True}], [{"key": f"WF-{t}", "label": "곁", "status": "active",
                                                                 "updated_at": "T3"}], [tail]], 2, a),
        "resent_reuse": ([[x], [{**x, "label": "다시 쓴 A 고침", "updated_at": "T3"}], [tail]], 2, a),
        "restarted": ([[{"key": a, "label": "원래 A 고침", "status": "active", "updated_at": "T1"}], "lost", [x], [tail]], 3, b),
        "dead_first": ([[{**x, "deleted": True}, tail]], None, b),
        "hidden_first": ([[{"key": a, "hidden": True, "deleted": True, "updated_at": "T2"}, tail]], None, b),
        "own_row_first": ([[{"key": a, "label": "원래 A 고침", "status": "active", "updated_at": "T2"}],
                           [{"key": f"WF-{t}", "label": "곁", "status": "active", "updated_at": "T3"}], [tail]], 2, a),
    }[shape]
    real_save = sp_core.save_rows

    async def save_rows(db_, type_slug, rows, *, got=None):
        out = await real_save(db_, type_slug, rows, got=got)
        if at_call is None and rows and rows[0].get("key") == a:
            await decide()                                      # X 묶음을 맞춘 뒤 · B 앞 — 같은 트랜잭션(굳기 전)
        return out

    async def before_call(i: int) -> None:
        if i == at_call:
            await decide()

    runs: list[int] = []
    try:
        await _task(db, a)
        await db.commit()
        monkeypatch.setattr(sp_core, "save_rows", save_rows)  # 받기 동안만(앞의 원래 A 를 넣을 때는 아니다)
        monkeypatch.setattr(plm_sync, "sync_all", _receive_pages(onto.TYPE_TASK, script, before_call=before_call))
        got = await plm_sync.sync_once(client=_QuietHub())
        runs.append(got.get("run_id"))
        assert got["ok"] and decided == [shape], got
        async with SessionLocal() as s:
            assert await _on(s, rep.id) == [f"{want}@dv1"], shape
    finally:
        await db.rollback()
        await _forget_tag(t, rep.id, f"ww {t}")
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.commit()


async def test_a_page_of_keyless_rows_needs_no_transaction(db):
    """key 없는 행만 든 묶음은 SQL 을 내지 않는다 — 쪽 사이 커밋 뒤라 트랜잭션이 아직 없어도 맞춘 key 기록(D-1 · `_wrote`)이 깨지지 않고, 트랜잭션이
    없을 때 그 자리는 버릴 dict 다(적대 검토 rvpy11 F1 — 예전엔 `_wrote` → `_this_transaction` 이 `weakref.ref(None)` 으로 TypeError 를 내 받기
    전체가 failed 였다 · 허브 스키마는 key 를 반드시 싣지만 무른 입력 하나에 받기가 멈추지 않게)."""
    await db.commit()                                   # 트랜잭션 없음(받기의 쪽 사이와 같은 자리)
    got = await sp_core.save_rows(db, f"t_{_tag()[:12]}", [{"label": "key 없음", "status": "active", "updated_at": "T1"}])
    assert (got["rows"], got["renamed"]) == (1, 0), got
    assert sp_core._this_transaction(db, sp_core._WRITTEN) == {}, "트랜잭션이 없을 때는 버릴 자리를 돌려준다"
    await db.rollback()


async def test_a_real_receive_with_a_keyless_row_is_not_stopped(db, monkeypatch, own_sync_lock):
    """실제 받기(`sync_once` — 쪽마다 굳힘)의 둘째 쪽이 key 없는 행 하나뿐이어도 받기는 끝까지 간다(적대 검토 rvpy11 F1 — 예전엔 failed)."""
    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    runs: list[int] = []
    try:
        monkeypatch.setattr(plm_sync, "sync_all", _receive_pages(onto.TYPE_TASK, [
            [{"key": f"WK-{t}", "label": "앞", "status": "active", "updated_at": "T1"}],
            [{"label": "key 없음", "status": "active", "updated_at": "T2"}]]))
        got = await plm_sync.sync_once(client=_QuietHub())
        runs.append(got.get("run_id"))
        assert got["ok"] and got["result"] == "ok", got
    finally:
        await db.rollback()
        await _forget_tag(t, "-", f"ww {t}")
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.commit()


@pytest.mark.parametrize("x_form", ["alive", "dead", "hidden"])
async def test_the_same_transaction_restamps_what_was_decided_after_the_rename_row(db, monkeypatch, own_sync_lock, x_form):
    """한 쪽(한 트랜잭션)에 [X(A — 산 · 무덤 · 숨김), B(옛 A)] 이고 B 행을 맞춘 **뒤** · 그 트랜잭션이 굳기 전에 사람이 A 로 판을 정한다 — 같은
    트랜잭션의 덮음이라 짝은 지금으로 찍히고 굳을 때 다시 찍혀(RVQ3) 그 판도 B 로 간다(사용자 결정 12-13 D-1 「같은 트랜잭션 판정도 그 기록으로
    한다」). 결정을 X 묶음 바로 뒤에 두는 시험은 이 창을 못 가른다 — 적대 검토 rvpy11 의 변이 d1_same_txn_counts(이 트랜잭션이 맞춘 key 도 굳은
    것으로 읽음)를 잡는다."""
    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    a, b = f"WA-{t}", f"WB-{t}"
    rep = _report(project=a, code="dv1")
    decided: list[str] = []
    x = {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "T2"}
    if x_form == "dead":
        x = {**x, "deleted": True}
    if x_form == "hidden":
        x = {"key": a, "hidden": True, "deleted": True, "updated_at": "T2"}
    tail = {"key": b, "label": "원래 A", "status": "active", "updated_at": "T4", "renamed_from": a, "previous_keys": [a]}
    real_save = sp_core.save_rows

    async def save_rows(db_, type_slug, rows, *, got=None):
        out = await real_save(db_, type_slug, rows, got=got)
        if rows and rows[0].get("key") == b and not decided:
            decided.append(x_form)
            async with SessionLocal() as s:                 # B 행을 맞춘 뒤 · 그 트랜잭션이 굳기 전(남의 눈엔 거울이 아직 원래 A)
                await _rev(s, rep, a, "dv1")
                await s.commit()
        return out

    runs: list[int] = []
    try:
        await _task(db, a)
        await db.commit()
        monkeypatch.setattr(sp_core, "save_rows", save_rows)
        monkeypatch.setattr(plm_sync, "sync_all", _receive_pages(onto.TYPE_TASK, [[x, tail]]))
        got = await plm_sync.sync_once(client=_QuietHub())
        runs.append(got.get("run_id"))
        assert got["ok"] and decided == [x_form], got
        async with SessionLocal() as s:
            assert await _on(s, rep.id) == [f"{b}@dv1"], x_form
    finally:
        await db.rollback()
        await _forget_tag(t, rep.id, f"ww {t}")
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.commit()


async def test_a_real_receive_moves_the_key_vacated_in_the_reuse_page_before_the_rename_onto_it(db, monkeypatch, own_sync_lock):
    """쪽 1 — O2: B → Q · X 가 A 를 다시 씀(새 객체). 쪽 2 — O: A → B. 허브에선 O2 가 B 를 비운 뒤 O 가 B 를 얻었다 — 반영은 짝의 처음 받은 때
    차례로 옮기므로 B → Q 가 A → B 보다 먼저 돌아야 O2 의 판은 Q 로, O 의 판은 B 로 간다. A → B 는 ② 로만 남긴 꼴이라 처음 받은 때가 쪽 1 이 굳은
    때(took)인데, 그 때는 쪽 1 이 굳기 바로 앞에 다시 찍은 B → Q 보다 늦어야 한다 — 굳은 때를 다시 찍기 **뒤의** 문장 시각으로 잰다(사용자 결정 12-13
    D-1 · 적대 검토 rvpy11 의 변이 d1_settle_before_restamp 를 잡는다 — 다시 찍기 앞에 재면 O 의 판이 B 의 O2 판에 섞여 함께 Q 로 갔다)."""
    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    a, b, q = f"WA-{t}", f"WB-{t}", f"WQ-{t}"
    rep_o, rep_o2 = _report(project=a, code="dv1"), _report(project=b, code="dv1")
    runs: list[int] = []
    try:
        await _task(db, a)
        await _task(db, b)
        await _rev(db, rep_o, a, "dv1")
        await _rev(db, rep_o2, b, "dv1")
        await db.commit()
        script = [
            [{"key": q, "label": "O2", "status": "active", "updated_at": "T2", "renamed_from": b, "previous_keys": [b]},
             {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "T3"}],
            [{"key": b, "label": "O", "status": "active", "updated_at": "T4", "renamed_from": a, "previous_keys": [a]}]]
        monkeypatch.setattr(plm_sync, "sync_all", _receive_pages(onto.TYPE_TASK, script))
        got = await plm_sync.sync_once(client=_QuietHub())
        runs.append(got.get("run_id"))
        assert got["ok"], got
        async with SessionLocal() as s:
            assert (await _on(s, rep_o.id), await _on(s, rep_o2.id)) == ([f"{b}@dv1"], [f"{q}@dv1"])
    finally:
        await db.rollback()
        await _forget_tag(t, rep_o.id, f"ww {t}")
        await _forget_tag(t, rep_o2.id, f"ww {t}")
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.commit()


async def test_a_failed_commit_between_pages_stops_the_receive_before_its_record_is_used(db, monkeypatch, own_sync_lock):
    """굳기 바로 앞(`_restamp_before_commit`)이 그 트랜잭션의 굳은 때를 받기의 기록에 덧붙인 뒤 COMMIT 이 깨지면 그 기록은 남는다(단위로 같은
    세션을 이으면 뒤 트랜잭션이 그 때를 앞선 덮음으로 쓴다). 운영 길(`sync_once`)은 쪽 사이 커밋이 깨지면 받기가 failed 로 멈추고 뒤 쪽을 받지 않으며
    세션을 버린다 — 그 기록이 쓰일 자리가 없음을 박는다(적대 검토 rvpy11 의 failed_commit_unit · 「커밋이 실패하면 기록을 걷는다」 는 굳은 뒤로
    기록을 미루는 듣개가 더 드는 넓은 고침이라 이 시험을 골랐다)."""
    from sqlalchemy import event

    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    a, b = f"WA-{t}", f"WB-{t}"
    x = {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "T2"}
    tail = {"key": b, "label": "원래 A", "status": "active", "updated_at": "T4", "renamed_from": a, "previous_keys": [a]}
    seen_tail: list[int] = []
    real_save = sp_core.save_rows

    async def save_rows(db_, type_slug, rows, *, got=None):
        if any(r.get("key") == b for r in rows):
            seen_tail.append(1)
        return await real_save(db_, type_slug, rows, got=got)

    orig_get = plm_sync._CommitBeforeCall.get
    calls = {"n": 0, "fired": False}

    async def get(self, path, params=None):
        calls["n"] += 1
        if calls["n"] == 2 and not calls["fired"]:          # 첫 쪽을 맞춘 뒤 · 둘째 부름 앞의 커밋을 정말 깨뜨린다(우리 듣개 뒤에 돈다)
            calls["fired"] = True

            def fail_once(session):
                event.remove(self._db.sync_session, "before_commit", fail_once)
                raise RuntimeError("쪽 사이 커밋 깨짐")

            event.listen(self._db.sync_session, "before_commit", fail_once)
        return await orig_get(self, path, params)

    runs: list[int] = []
    try:
        await _task(db, a)
        await db.commit()
        monkeypatch.setattr(sp_core, "save_rows", save_rows)
        monkeypatch.setattr(plm_sync._CommitBeforeCall, "get", get)
        monkeypatch.setattr(plm_sync, "sync_all", _receive_pages(onto.TYPE_TASK, [[x], [tail]]))
        got = await plm_sync.sync_once(client=_QuietHub())
        runs.append(got.get("run_id"))
        assert calls["fired"] and got["result"] == "failed" and not seen_tail, (got, seen_tail)
    finally:
        await db.rollback()
        await _forget_tag(t, "-", f"ww {t}")
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.commit()


@pytest.mark.parametrize("decide_at", [1, 2])
async def test_known_limit_a_reuse_settled_before_a_restart_is_stamped_when_received_again(db, monkeypatch, own_sync_lock, decide_at):
    """알려진 한계(사용자 결정 12-14 D-1r 「동작은 두고 … 노트 · 키트 알림 글에 한계로 적는다」) — [다시 쓴 A] | 커서 잃음 → 처음부터 [다시 쓴 A] |
    [B(옛 A)]. 받기의 굳은 기록은 「이번 받기」 와 같이 다시 시작한 데서 새로 열리므로 다시 시작 앞에 굳은 다시 쓴 A 는 기록에서 빠지고, 짝 A → B 는
    다시 받은 쪽이 굳은 때로 찍힌다 — 첫 쪽이 굳기 전(decide_at 1)은 물론 굳은 뒤(decide_at 2 — 그때 남의 눈엔 거울이 이미 다시 쓴 A)에 정한 판도
    B 로 간다(봉투로 못 가름 · 앞 판에서 원래 것 자신을 맞춘 꼴과 섞이지 않게 기록을 새로 연다 — 시험 restarted)."""
    from app.database import SessionLocal
    from app.models import OntoSyncRun
    from app.worker import plm_sync
    _sync_on(monkeypatch)
    t = _tag()
    a, b = f"WA-{t}", f"WB-{t}"
    rep = _report(project=a, code="dv1")
    decided: list[int] = []

    async def before_call(i: int) -> None:
        if i == decide_at and not decided:
            decided.append(i)
            async with SessionLocal() as s:
                await _rev(s, rep, a, "dv1")
                await s.commit()

    x = {"key": a, "label": "다시 쓴 A", "status": "active", "updated_at": "T2"}
    tail = {"key": b, "label": "원래 A", "status": "active", "updated_at": "T4", "renamed_from": a, "previous_keys": [a]}
    runs: list[int] = []
    try:
        await _task(db, a)
        await db.commit()
        monkeypatch.setattr(plm_sync, "sync_all", _receive_pages(onto.TYPE_TASK, [[x], "lost", [x], [tail]], before_call=before_call))
        got = await plm_sync.sync_once(client=_QuietHub())
        runs.append(got.get("run_id"))
        assert got["ok"] and decided == [decide_at], got
        async with SessionLocal() as s:
            assert await _on(s, rep.id) == [f"{b}@dv1"], decide_at
    finally:
        await db.rollback()
        await _forget_tag(t, rep.id, f"ww {t}")
        async with SessionLocal() as s:
            await s.execute(delete(OntoSyncRun).where(OntoSyncRun.id.in_([r for r in runs if r] or [-1])))
            await s.commit()


@pytest.mark.parametrize("chain", [False, True])
async def test_a_deferred_rename_also_holds_back_the_rename_onto_its_old_key(db, monkeypatch, chain):
    """A → B 뒤 X → A. 반영 ① 에서 A → B 가 미뤄지면(그 과제의 리포트를 누가 쥐고 있다) 뒤의 X → A 도 함께 미룬다 — 돌리면 X 의 판이 아직 A 에
    있는 원래 판에 접혀 다음 반영이 둘을 함께 B 로 옮겼다(적대 검토 RVQ4). 이어진 꼴(chain — Y → X 까지)도 함께 미룬다. 다음 반영이 받은
    차례대로 원래 A 의 판은 B 로, X 의 판은 A 로(Y 의 판은 X 로) 옮긴다(13절)."""
    t = _tag()
    a, b, x, y = f"QA-{t}", f"QB-{t}", f"QX-{t}", f"QY-{t}"
    try:
        await _task(db, a)
        await _task(db, x)
        await _task(db, y)
        r1, r2, r3 = _report(project=a, code="dv1"), _report(project=x, code="dv1"), _report(project=y, code="dv1")
        await _rev(db, r1, a, "dv1")
        await _rev(db, r2, x, "dv1")
        await _rev(db, r3, y, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": a, "label": "X 였던 것", "renamed_from": x, "previous_keys": [x], "updated_at": "T3"})
        if chain:
            await _hub(db, onto.TYPE_TASK, {"key": x, "label": "Y 였던 것", "renamed_from": y, "previous_keys": [y], "updated_at": "T4"})
        real = onto.move_task_revisions
        calls: list[str] = []

        async def once(db_, from_key, to_key, **kw):
            calls.append(from_key)
            if from_key == a and calls.count(a) == 1:           # 첫 반영의 A → B 만 미룬다
                return {"from": from_key, "to": to_key, "revisions": 0, "collapsed": 0, "reports": 0, "edges": 0,
                        "aliases": 0, "dropped": [], "deferred": True, "detail": "끼워 넣은 미룸"}
            return await real(db_, from_key, to_key, **kw)

        monkeypatch.setattr(onto, "move_task_revisions", once)
        first = await onto.reflect_after_sync(db)
        assert first["deferred"] == (3 if chain else 2) and calls == [a], (first, calls)
        assert (await _on(db, r1.id), await _on(db, r2.id), await _on(db, r3.id)) == ([f"{a}@dv1"], [f"{x}@dv1"], [f"{y}@dv1"]), \
            "미룬 반영이 무엇을 옮겼다"
        second = await onto.reflect_after_sync(db)
        want3 = [f"{x}@dv1"] if chain else [f"{y}@dv1"]
        assert (await _on(db, r1.id), await _on(db, r2.id), await _on(db, r3.id)) == ([f"{b}@dv1"], [f"{a}@dv1"], want3), second
    finally:
        await db.rollback()


async def test_a_renamed_model_is_followed_in_the_revision(db):
    t = _tag()
    task, m1, m2 = f"L2T-{t}", f"M1-{t}", f"M2-{t}"
    try:
        await _task(db, task)
        await _hub(db, onto.TYPE_MODEL, {"key": m1, "label": m1, "properties": {"task": task}})
        key = await _rev(db, _report(), task, "dv1", model_key=m1)
        await _hub(db, onto.TYPE_MODEL, {"key": m2, "label": m2, "renamed_from": m1, "previous_keys": [m1],
                                         "properties": {"task": task}, "updated_at": "T2"})
        got = await onto.reflect_after_sync(db)
        assert got["models"] >= 1, got
        assert (await _rev_obj(db, key)).properties["model"] == m2
    finally:
        await db.rollback()


# ── 합침 — 알리고 사람이 옮긴다 ──────────────────────────────────────────────

async def test_a_merged_task_is_announced_not_moved_then_moved_by_a_person(db):
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        rep = _report(project=a, code="dv1")
        await _rev(db, rep, a, "dv1")
        assert (await onto.confirm_alias(db, alias=f"free-{t}", key=a))["ok"]
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})

        got = await onto.reflect_after_sync(db)
        assert got["merged_waiting"] >= 1, got
        assert [x["code"] for x in await onto.history(db, a)] == ["dv1"], "합침을 저절로 옮겼다(사용자 결정 위반)"
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and waiting[0]["into"] == b and waiting[0]["revisions"] == [f"{a}@dv1"], waiting
        assert (waiting[0]["reports"], waiting[0]["aliases"], waiting[0]["into_active"]) == (1, 1, True)
        st = await onto.task_state(db, a)
        assert (st["state"], st["into"]) == ("merged", b), st

        moved = await onto.move_merged_task(db, a, by="admin@x", note="확인함")
        assert moved["ok"] and moved["revisions"] == 1 and moved["aliases"] == 1, moved
        assert [(x["code"], x["reports"]) for x in await onto.history(db, b)] == [("dv1", [rep.id])]
        assert not [m for m in await onto.merged_tasks(db) if m["key"] == a], "옮긴 뒤에도 목록에 남았다"
        obj = await _rev_obj(db, f"{b}@dv1")
        assert obj.properties["moves"][-1]["by"] == "admin@x" and onto.MOVE_MERGE in obj.properties["moves"][-1]["why"]
        mm = await onto.mismatch(db, rep)
        assert mm and mm["kind"] == "merged", mm       # 수동 메타는 고치지 않는다 — 옛 이름일 뿐이라고 말한다
    finally:
        await db.rollback()


async def test_only_a_merged_task_can_be_moved(db):
    t = _tag()
    a = f"L2A-{t}"
    try:
        await _task(db, a)
        got = await onto.move_merged_task(db, a)
        assert not got["ok"] and got["error"] == "not_merged", got
    finally:
        await db.rollback()


async def test_the_merge_target_is_followed_to_its_end(db):
    """A 를 B 로 합쳤는데 B 가 C 로 바뀌었으면 받는 곳은 C — 옛 B 로 옮기면 다음 반영이 또 옮겨야 한다."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": c, "renamed_from": b, "previous_keys": [b], "updated_at": "T3"})
        assert (await onto.task_state(db, a))["into"] == c
    finally:
        await db.rollback()


async def test_a_merge_into_a_gone_task_is_refused(db):
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _rev(db, _report(), a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"},
                   {"key": b, "deleted": True, "updated_at": "T2"})
        got = await onto.move_merged_task(db, a)
        assert not got["ok"] and got["error"] == "target_gone", got
        assert [x["code"] for x in await onto.history(db, a)] == ["dv1"], "거절했는데 옮겼다"
    finally:
        await db.rollback()


async def test_moving_a_merged_task_keeps_a_persons_old_line_a_persons(db):
    """합친 과제를 관리자가 옮길 때도 같다 — 받는 과제에 같은 코드의 기계 판이 있으면 사람이 정한 것이 그 판으로 가고, 사람의 옛
    선은 사람 선으로 남는다. 예전엔 기계 판에 표시 없이 얹혀 다음 자동 잇기가 옮겼다(재검토 11-14 F-02)."""
    t = _tag()
    a, b, c = f"L2A-{t}", f"L2B-{t}", f"L2C-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        await _task(db, c)
        r_h, r_m = _report(), _report()
        await _rev(db, r_h, a, "dv1", note="사람이 정했다")
        assert (await _machine(db, r_m, b, "dv1"))["ok"]
        await _legacy(db, r_h)
        await _legacy(db, r_m)
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})

        got = await onto.move_merged_task(db, a, by="admin@x")
        assert got["ok"] and (got["collapsed"], got["reports"]) == (1, 1), got
        kept = (await _rev_obj(db, f"{b}@dv1")).properties
        assert (kept.get("rev_source"), kept.get("decided_by"), kept.get("note")) == ("manual", "t@x", "사람이 정했다"), kept
        mine = await onto.linked_revision(db, r_h)
        assert (mine["key"], mine["source"]) == (f"{b}@dv1", "manual"), mine
        assert (await onto.linked_revision(db, r_m))["source"] == "eng_meta"
        assert (await _machine(db, r_h, c, "dv2", onto.SOURCE_RULE)).get("error") == "kept_manual"
        assert (await _machine(db, r_m, c, "dv2", onto.SOURCE_RULE))["ok"], "기계 선이 사람 선으로 굳었다"
    finally:
        await db.rollback()


async def test_a_supersedes_line_that_would_loop_is_cut_not_moved(db):
    """옮긴 끝이 개정 줄을 돌게 만들면 옮기지 않고 끊는다(기록에 남긴다) — 줄을 따라가는 질의가 돈다."""
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    try:
        await _task(db, a)
        await _task(db, b)
        a2 = await _rev(db, _report(), a, "dv2")
        b1 = await _rev(db, _report(), b, "dv1", supersedes=a2)        # 과제를 건너 앞 판을 둔 줄
        b2 = await _rev(db, _report(), b, "dv2", supersedes=b1)
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})
        got = await onto.move_merged_task(db, a)
        assert got["ok"] and got["collapsed"] == 1, got
        assert got["dropped"] == [f"{b1} → {a2}"], got     # b1 → b2 로 옮기면 b2 → b1 → b2 가 돈다
        assert await onto._ancestors(db, b2) == {b2, b1}
    finally:
        await db.rollback()


# ── 과제 검색(KR-01 · KR-16 다시) ────────────────────────────────────────────

async def test_ranking_happens_before_truncation(db):
    """예전에는 key 순으로 limit×5 개를 먼저 자르고 그 안에서만 순위를 매겼다 — 앞부분 일치가 창 밖으로 밀렸다."""
    q = f"zq{_tag()}"
    try:
        for i in range(12):
            await _task(db, f"a-{q}-{i:02d}")           # 낱말 경계 — key 순으로는 앞
        await _task(db, f"{q}-prime")                   # 앞부분 — key 순으로는 뒤
        got = await onto.search_tasks(db, q, limit=2)
        assert [i["key"] for i in got["items"]][0] == f"{q}-prime", got["items"]
        assert [i["match_kind"] for i in got["items"]] == ["prefix", "word"]
        assert (got["total"], got["truncated"]) == (13, True)
    finally:
        await db.rollback()


async def test_each_row_says_how_it_matched(db):
    q = f"kq{_tag()}"
    try:
        await _task(db, f"{q}x")
        await _task(db, f"x-{q}")
        await _task(db, f"x{q}y")
        await _task(db, f"T-{_tag()}", task_code=f"C/{q}")
        got = {i["key"]: (i["matched_by"], i["match_kind"]) for i in (await onto.search_tasks(db, q))["items"]}
        assert got[f"{q}x"] == ("task_name", "prefix")
        assert got[f"x-{q}"] == ("task_name", "word")
        assert got[f"x{q}y"] == ("task_name", "substring")
        assert ("task_code", "word") in got.values(), got
    finally:
        await db.rollback()


async def test_hub_and_our_aliases_are_searched_and_resolved(db):
    t = _tag()
    t1, t2, t3 = f"AL1-{t}", f"AL2-{t}", f"AL3-{t}"
    try:
        await _task(db, t1, aliases=[f"OLD-{t}", f"DUP-{t}"])
        await _task(db, t3, aliases=[f"DUP-{t}"])
        await _task(db, t2)
        assert (await onto.confirm_alias(db, alias=f"FREE-{t}", key=t2))["ok"]

        hub = (await onto.search_tasks(db, f"OLD-{t}"))["items"]
        assert [(i["key"], i["matched_by"], i["alias_source"], i["matched_alias"]) for i in hub] == \
            [(t1, "alias", "hub", f"OLD-{t}")], hub
        ours = (await onto.search_tasks(db, f"FREE-{t}"))["items"]
        assert [(i["key"], i["matched_by"], i["alias_source"]) for i in ours] == [(t2, "alias", "dynaforge")], ours

        assert await onto.resolve_task(db, f"OLD-{t}") == (t1, "hub_alias")
        assert await onto.resolve_task(db, f"DUP-{t}") == ("", ""), "두 과제가 가진 별칭으로 풀었다(짐작이다)"
        cands = {c["key"] for c in await onto.task_candidates(db, f"dup{t}")}
        assert {t1, t3} <= cands, cands                 # 풀지는 않고 후보로 둘 다 보인다
        # 사람이 이 플랫폼에서 정한 별칭과 허브 별칭이 엇갈리면 어느 쪽도 조용히 이기지 않는다 — 풀지 않고 둘 다 후보로 보인다
        # (검토 R8 · 11-11 — 예전엔 우리 별칭이 먼저였다. 정확 일치는 원천이 하나로 모일 때만이다)
        assert (await onto.confirm_alias(db, alias=f"OLD-{t}", key=t2))["ok"]
        assert await onto.resolve_task(db, f"OLD-{t}") == ("", "")
        cands, ambiguous = await onto.candidates_for(db, f"OLD-{t}")
        assert ambiguous and [(c["key"], c["why"]) for c in cands][:2] == \
            [(t2, "사람이 붙인 별칭이 가리킵니다"), (t1, "허브 별칭이 글자 그대로 같습니다")], cands
    finally:
        await db.rollback()


async def test_deprecated_tasks_are_hidden_only_from_new_choices(db):
    """그만 씀 — 새로 고르는 목록(후보)에서만 숨긴다. 검색 · 풀기 · 이미 이은 것에는 그대로(사용자 결정 10-30)."""
    t = _tag()
    key = f"DEP-{t}"
    try:
        await _hub(db, onto.TYPE_TASK, {"key": key, "label": key, "status": "deprecated"})
        assert key not in {c["key"] for c in await onto.task_candidates(db, f"dep{t}")}
        found = (await onto.search_tasks(db, key))["items"]
        assert [(i["key"], i["status"]) for i in found] == [(key, "deprecated")]
        assert await onto.resolve_task(db, key) == (key, "exact")
        assert (await onto.task_state(db, key))["state"] == "deprecated"
    finally:
        await db.rollback()


# ── 라우트 — 보기 · 합친 과제 옮기기 · 개정 패널(커밋하고 치운다) ─────────────

async def _client():
    from httpx import ASGITransport

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    app = create_app()
    app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
    return app, ASGITransport(app=app, raise_app_exceptions=False)


async def _user(db, *, admin: bool = False) -> User:
    from app.shared import security
    u = User(email=f"l2_{ulid.new().str}@kooremapper.test", password_hash=security.hash_password("x"),
             is_active=True, is_system_admin=admin)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _wipe(db, t: str, *users: User, session_id: str = "") -> None:
    like = f"%{t}%"
    await db.execute(delete(OntoRelation).where(OntoRelation.src_key.like(like) | OntoRelation.dst_key.like(like)))
    await db.execute(delete(OntoObject).where(OntoObject.key.like(like)))
    await db.execute(delete(OntoPreviousKey).where(OntoPreviousKey.key.like(like)))
    await db.execute(delete(OntoAlias).where(OntoAlias.key.like(like)))
    if session_id:
        await db.execute(delete(OntoRelation).where(OntoRelation.src_key.in_(
            select(ImpactReport.id).where(ImpactReport.session_id == session_id))))
        await db.execute(delete(ImpactReport).where(ImpactReport.session_id == session_id))
        await db.execute(delete(Session).where(Session.id == session_id))
    for u in users:
        await db.execute(delete(User).where(User.id == u.id))
    await db.commit()


async def test_the_browse_routes_show_states_edges_and_old_keys(db):
    import httpx

    from app.shared.auth import get_current_user
    t = _tag()
    ty, rel = f"t_{t}", f"r_{t}"
    u = await _user(db)
    try:
        await _hub(db, ty, {"key": f"X0-{t}", "label": "하나"},
                   {"key": f"X2-{t}", "label": "둘", "status": "deprecated"},
                   {"key": f"X3-{t}", "label": "셋"})
        await _hub(db, ty, {"key": f"X1-{t}", "label": "하나", "renamed_from": f"X0-{t}",
                            "previous_keys": [f"X0-{t}"], "updated_at": "T2"},
                   {"key": f"X3-{t}", "deleted": True, "updated_at": "T2"})
        await sp_core.save_relations(db, ty, [{"src": f"X1-{t}", "relation": rel, "dst": f"X2-{t}",
                                               "dst_type": ty, "evidence_note": "근거", "updated_at": "T2"}])
        await db.commit()
        app, transport = await _client()
        app.dependency_overrides[get_current_user] = lambda: u
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            types = (await c.get(f"{P}/ontology/types")).json()["data"]["types"]
            mine = [x for x in types if x["slug"] == ty]
            assert mine and mine[0]["counts"] == {"total": 3, "active": 1, "deprecated": 1, "inactive": 1,
                                                  "hidden": 0}, mine
            for state, want in (("active", [f"X1-{t}"]), ("deprecated", [f"X2-{t}"]), ("inactive", [f"X3-{t}"])):
                r = await c.get(f"{P}/ontology/objects", params={"type": ty, "state": state})
                assert [i["key"] for i in r.json()["data"]["items"]] == want, (state, r.text[:300])
            one = (await c.get(f"{P}/ontology/objects/{ty}/X1-{t}")).json()["data"]
            assert one["object"]["properties"] == {} and one["previous"] == [f"X0-{t}"], one
            assert [(e["relation"], e["key"], e["label"], e["evidence_note"]) for e in one["out"]] == \
                [(rel, f"X2-{t}", "둘", "근거")], one["out"]
            old = (await c.get(f"{P}/ontology/objects/{ty}/X0-{t}")).json()["data"]
            assert old["renamed_to"] == f"X1-{t}", old          # 옛 식별자로 물으면 지금 것을 알려 준다
            assert (await c.get(f"{P}/ontology/objects", params={"type": ty, "state": "x"})).status_code == 422
    finally:
        await _wipe(db, t, u)


@pytest.mark.usefixtures("own_sync_lock")
async def test_the_panel_hears_of_a_merge_and_only_an_admin_moves_it(db):
    import httpx

    from app.shared import storage
    from app.shared.auth import get_current_user
    from app.worker import plm_sync
    # 옮기기 라우트는 받기 잠금을 잡는다 — 진짜 이름이면 dev DB 의 다른 실행과 엮여 409 로 빨개진다(재검토 11-14 F-17)
    assert plm_sync.LOCK_NAME.startswith("dynaforge.sp_core_sync.test."), plm_sync.LOCK_NAME
    t = _tag()
    a, b = f"L2A-{t}", f"L2B-{t}"
    owner, admin = await _user(db), await _user(db, admin=True)
    sid = ulid.new().str
    db.add(Session(id=sid, user_id=owner.id, name="l2", storage_path=storage.session_rel_dir(owner.id, sid)))
    await db.commit()
    try:
        await _task(db, a)
        await _task(db, b)
        rep = ImpactReport(id=ulid.new().str, session_id=sid, user_id=owner.id, kind="sphere",
                           eng_meta={"project": a, "dev_revision": {"code": "dv1"}}, n_cases=0)
        db.add(rep)
        await db.flush()
        await _rev(db, rep, a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})
        await db.commit()
        app, transport = await _client()
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            app.dependency_overrides[get_current_user] = lambda: owner
            d = (await c.get(f"{P}/reports/{rep.id}/revision")).json()["data"]
            assert d["linked"] == {"key": f"{a}@dv1", "task": a, "code": "dv1", "source": "manual"}, d   # 선을 누가 이었나
            assert (d["task_state"]["state"], d["task_state"]["into"]) == ("merged", b), d["task_state"]
            refused = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={})
            assert refused.status_code == 403, refused.text[:200]      # 남의 리포트까지 옮기는 일 — 관리자만

            app.dependency_overrides[get_current_user] = lambda: admin
            listed = (await c.get(f"{P}/ontology/merged-tasks")).json()["data"]
            assert [m["into"] for m in listed if m["key"] == a] == [b], listed
            r = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={"note": "확인"})
            assert r.status_code == 200 and r.json()["data"]["revisions"] == 1, r.text[:300]
            runs = await c.get(f"{P}/ontology/sync/runs")
            assert runs.status_code == 200 and isinstance(runs.json()["data"], list)

            app.dependency_overrides[get_current_user] = lambda: owner
            d2 = (await c.get(f"{P}/reports/{rep.id}/revision")).json()["data"]
            assert d2["linked"]["key"] == f"{b}@dv1" and d2["mismatch"]["kind"] == "merged", d2
    finally:
        await _wipe(db, t, owner, admin, session_id=sid)


# ── 합친 과제 옮기기가 다른 트랜잭션과 겹칠 때(재검토 11-14 F-08) — 두 세션을 실제로 겹친다 ─────────────

async def _merged_case(db, t: str, users: list, sid: str):
    """합쳐진 과제 A(리포트 하나가 `A@dv1` 에 사람 선) · 살아 있는 B · 주인 · 관리자를 **커밋해** 둔다 — 치우는 것은 부른 쪽 `_wipe`.

    만든 사용자는 만드는 대로 `users` 에 담는다 — 중간에 깨져도 부른 쪽이 그때까지 만든 것을 치운다."""
    from app.shared import storage
    a, b = f"L2A-{t}", f"L2B-{t}"
    users.append(await _user(db))
    users.append(await _user(db, admin=True))
    owner, admin = users
    db.add(Session(id=sid, user_id=owner.id, name="l2", storage_path=storage.session_rel_dir(owner.id, sid)))
    await db.commit()
    await _task(db, a)
    await _task(db, b)
    rep = ImpactReport(id=ulid.new().str, session_id=sid, user_id=owner.id, kind="sphere",
                       eng_meta={"project": a, "dev_revision": {"code": "dv1"}}, n_cases=0)
    db.add(rep)
    await db.flush()
    await _rev(db, rep, a, "dv1")
    await _hub(db, onto.TYPE_TASK, {"key": a, "deleted": True, "merged_into": b, "updated_at": "T2"})
    await db.commit()
    return a, b, rep, admin


async def _late_report(db, sid: str, user_id: int) -> str:
    """그 세션에 아직 아무 판에도 안 이어진 리포트 하나를 커밋해 둔다(치우는 것은 `_wipe` — 세션째)."""
    rep = ImpactReport(id=ulid.new().str, session_id=sid, user_id=user_id, kind="sphere", n_cases=0)
    db.add(rep)
    await db.commit()
    return rep.id


@pytest.mark.usefixtures("own_sync_lock")
async def test_a_move_pressed_while_a_report_is_held_answers_busy_at_once(db):
    """합친 과제 옮기기는 그 과제의 리포트를 다른 트랜잭션이 쥐고 있으면 **기다리지 않고** 409 `busy` 다(아무것도 안 옮긴다) — 놓인 뒤
    다시 누르면 옮긴다. 예전엔 첫 리포트 잠금이 기다려서, 누름이 그 트랜잭션이 끝날 때까지 답이 없었다."""
    import asyncio

    import httpx

    from app.database import SessionLocal
    from app.shared.auth import get_current_user
    t, users, sid = _tag(), [], ulid.new().str
    try:
        a, _, rep, admin = await _merged_case(db, t, users, sid)
        app, transport = await _client()
        app.dependency_overrides[get_current_user] = lambda: admin
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c, SessionLocal() as other:
            await onto.lock_reports(other, [rep.id])     # 메타 고침 · 손 확정 · 반입 때 잇기가 맨 먼저 하는 일 — 커밋 전이다
            press = asyncio.ensure_future(c.post(f"{P}/ontology/merged-tasks/{a}/move", json={}))
            try:
                done, _ = await asyncio.wait({press}, timeout=5.0)
            finally:
                await other.rollback()                   # 놓는다 — 기다리던 누름이 있으면 여기서 풀린다
            r = await asyncio.wait_for(press, 30)
            assert done, f"누름이 리포트 행을 기다렸다(놓인 뒤의 답 {r.status_code}) — 409 busy 로 바로 답해야 한다"
            msg = r.json()["message"]
            assert r.status_code == 409 and msg.startswith("busy: ") and "고치는 중인 리포트" in msg, (r.status_code, r.text[:300])
            listed = (await c.get(f"{P}/ontology/merged-tasks")).json()["data"]
            assert [m["revisions"] for m in listed if m["key"] == a] == [[f"{a}@dv1"]], "busy 로 답하고도 옮겼다"
            again = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={})
            assert again.status_code == 200 and again.json()["data"]["revisions"] == 1, again.text[:300]
    finally:
        await _wipe(db, t, *users, session_id=sid)


@pytest.mark.usefixtures("own_sync_lock")
async def test_a_move_pressed_while_the_sync_lock_is_held_is_refused_and_names_who_may_hold_it(db):
    """합친 과제 옮기기는 받기 잠금이 잡혀 있으면 409 `busy` 로 아무것도 옮기지 않는다(규칙 14). 문구는 그 잠금을 쥐는 길을 모두 댄다 —
    예전엔 「받는 중」 뿐이라 일괄 적용 · 리포트 하나의 과제 잇기가 쥔 것도 받기 탓으로 읽혔다(재검토 11-14 F-14)."""
    import httpx

    from app.database import SessionLocal
    from app.shared.auth import get_current_user
    from app.worker import plm_sync
    t, users, sid = _tag(), [], ulid.new().str
    try:
        a, _, _, admin = await _merged_case(db, t, users, sid)
        app, transport = await _client()
        app.dependency_overrides[get_current_user] = lambda: admin
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c, SessionLocal() as other:
            assert await plm_sync.try_lock(other)
            try:
                r = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={})
            finally:
                await other.rollback()
            msg = r.json()["message"]
            assert r.status_code == 409 and msg == plm_sync.BUSY_PRESS, (r.status_code, r.text[:300])   # 두 누름이 같은 글
            listed = (await c.get(f"{P}/ontology/merged-tasks")).json()["data"]
            assert [m["revisions"] for m in listed if m["key"] == a] == [[f"{a}@dv1"]], "busy 로 답하고도 옮겼다"
    finally:
        await _wipe(db, t, *users, session_id=sid)


@pytest.mark.usefixtures("own_sync_lock")
async def test_a_move_pressed_while_a_revision_is_held_answers_busy_at_once_then_carries_the_late_line(db):
    """옮길 판의 **이름**을 다른 트랜잭션이 쥐고 있어도(새 리포트를 그 판에 손으로 확정하는 중 — 커밋 전) 누름은 기다리지 않고 409
    `busy` 다. 그 트랜잭션이 끝난 뒤 다시 누르면 그새 이어진 선까지 옮긴다."""
    import asyncio

    import httpx

    from app.database import SessionLocal
    from app.shared.auth import get_current_user
    t, users, sid = _tag(), [], ulid.new().str
    try:
        a, b, _, admin = await _merged_case(db, t, users, sid)
        late = await _late_report(db, sid, users[0].id)
        app, transport = await _client()
        app.dependency_overrides[get_current_user] = lambda: admin
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c, SessionLocal() as other:
            await _rev(other, await other.get(ImpactReport, late), a, "dv1")     # 커밋 전 — 그 리포트 행과 판 이름 A@dv1 을 쥔다
            press = asyncio.ensure_future(c.post(f"{P}/ontology/merged-tasks/{a}/move", json={}))
            try:
                done, _ = await asyncio.wait({press}, timeout=5.0)
                await other.commit()                     # 손 확정이 끝난다 — 기다리던 누름이 있으면 여기서 풀린다
            finally:
                await other.rollback()
            r = await asyncio.wait_for(press, 30)
            assert done, f"누름이 판 이름을 기다렸다(놓인 뒤의 답 {r.status_code}) — 409 busy 로 바로 답해야 한다"
            msg = r.json()["message"]
            assert r.status_code == 409 and msg.startswith("busy: ") and "고치는 중인 판" in msg, (r.status_code, r.text[:300])
            again = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={})
            assert again.status_code == 200 and again.json()["data"]["revisions"] == 1, again.text[:300]
            app.dependency_overrides[get_current_user] = lambda: users[0]
            d = (await c.get(f"{P}/reports/{late}/revision")).json()["data"]
            assert d["linked"]["key"] == f"{b}@dv1", d["linked"]                 # 그새 이어진 선도 함께 옮겨 갔다
    finally:
        await _wipe(db, t, *users, session_id=sid)


@pytest.mark.usefixtures("own_sync_lock")
async def test_a_move_whose_revisions_changed_meanwhile_says_so_and_moves_on_the_next_press(db, monkeypatch):
    """누름이 옮길 판을 읽은 뒤 잠그기 전에 그 과제에 새 판이 생기면 아무것도 옮기지 않고 409 `busy` 다 — 까닭은 「옮길 판이 그새
    달라졌다」 이지 「누가 고치는 중」 이 아니다(예전엔 일어나지 않은 까닭을 댔다). 다시 누르면 새 판까지 옮긴다."""
    import httpx

    from app.database import SessionLocal
    from app.shared.auth import get_current_user
    t, users, sid = _tag(), [], ulid.new().str
    try:
        a, _, _, admin = await _merged_case(db, t, users, sid)
        late = await _late_report(db, sid, users[0].id)
        real, slipped = onto.lock_revision_names, []

        async def slip_in_a_new_revision(sdb, keys, **kw):
            """옮기기가 판 이름을 잠그려는 바로 그때 — 다른 트랜잭션이 그 과제의 새 판 A@dv2 를 만들어 커밋한다(한 번만)."""
            if not slipped:
                slipped.append(True)
                async with SessionLocal() as other:
                    await _rev(other, await other.get(ImpactReport, late), a, "dv2")
                    await other.commit()
            return await real(sdb, keys, **kw)

        monkeypatch.setattr(onto, "lock_revision_names", slip_in_a_new_revision)
        app, transport = await _client()
        app.dependency_overrides[get_current_user] = lambda: admin
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={})
            msg = r.json()["message"]
            assert slipped and r.status_code == 409 and msg.startswith("busy: ") and "달라졌습니다" in msg, (r.status_code, r.text[:300])
            assert "고치는 중" not in msg, f"일어나지 않은 까닭을 댔다: {msg}"
            again = await c.post(f"{P}/ontology/merged-tasks/{a}/move", json={})
            assert again.status_code == 200 and again.json()["data"]["revisions"] == 2, again.text[:300]
    finally:
        await _wipe(db, t, *users, session_id=sid)


async def test_a_task_moved_to_another_type_is_announced_and_not_moved(db):
    """키트 11-28 · 규칙 17 — 허브가 과제 타입을 다른 타입으로 합쳐 옮기면(층 1 이 옛 행을 비활성 · moved_to 로 둔다) 우리 개정 · 별칭은
    그대로 두고 관리자 목록에 알린다(사용자 결정 11-30 「합침과 같게 — 알리고 사람이 옮긴다」). 한 번 눌러 옮기는 길은 없다."""
    t = _tag()
    a, there = f"L2M-{t}", f"plm_moved_{t[-8:]}"
    try:
        await _task(db, a)
        rep = _report(project=a, code="dv1")
        await _rev(db, rep, a, "dv1")
        assert (await onto.confirm_alias(db, alias=f"free-{t}", key=a))["ok"]
        await _hub(db, there, {"key": a, "label": f"옮긴 {a}", "updated_at": "T2"})
        await db.execute(update(OntoObject).where(OntoObject.type_slug == onto.TYPE_TASK, OntoObject.key == a)
                         .values(deleted=True, moved_to=there))            # 층 1 이 옮겨 놓은 모양(_settle_moved)

        got = await onto.reflect_after_sync(db)
        assert got["merged_waiting"] >= 1, got
        assert [x["code"] for x in await onto.history(db, a)] == ["dv1"], "옮김을 저절로 따라갔다(사용자 결정 위반)"
        waiting = [m for m in await onto.merged_tasks(db) if m["key"] == a]
        assert waiting and (waiting[0]["moved_to"], waiting[0]["movable"], waiting[0]["into"], waiting[0]["into_active"]) \
            == (there, False, a, True), waiting
        assert (waiting[0]["revisions"], waiting[0]["aliases"]) == ([f"{a}@dv1"], 1)
        st = await onto.task_state(db, a)
        assert (st["state"], st["moved_to"], st["into_label"]) == ("moved", there, f"옮긴 {a}"), st
        refused = await onto.move_merged_task(db, a, by="admin@x")
        assert not refused["ok"] and refused["error"] == "moved_type" and there in refused["detail"], refused
    finally:
        await db.rollback()


# ── 때 규칙의 구멍 막기(적대 검토 12-05 §2 — 고침 일꾼 시험이 못 잡던 변이 열넷을 잡는 꼴) ──────────────────────────────

async def _named(db, key: str, **kw) -> None:
    """허브 과제 한 행(바뀐 때 · 처지를 함께 준다)."""
    await _hub(db, onto.TYPE_TASK, {"key": key, "label": f"과제 {key}", **kw})


async def _ledger_like(db, t: str, type_slug: str | None = None) -> dict:
    return {o: (k, at) for o, k, at in (await db.execute(select(
        OntoPreviousKey.old_key, OntoPreviousKey.key, OntoPreviousKey.seen_at).where(
        OntoPreviousKey.type_slug == (type_slug or onto.TYPE_TASK), OntoPreviousKey.old_key.like(f"%{t}%")))).all()}


async def _retired(db, rep, task_key: str, code: str, then: str) -> None:
    """기계 판(`rule`)을 만들고 그 리포트를 같은 과제의 다른 판에 사람이 확정해 기계 판을 걷게 한다(`_retire_if_empty`)."""
    got = await onto.set_revision(db, rep, task_key=task_key, code=code, source="rule")
    assert got["ok"], got
    await _rev(db, rep, task_key, then)
    o = await _rev_obj(db, f"{task_key}@{code}")
    assert o is not None and o.deleted, "기계 판이 걷히지 않았다 — 시험 전제가 틀렸다"


@pytest.mark.parametrize("shape", ["rename_in", "fold_into_reuse_made"])
async def test_a_revision_moved_in_from_a_merged_task_counts_from_the_move(db, shape):
    """읽기 ⓐ — 합친 과제 옮기기로 재사용 A 에 온 X 의 판 · 별칭은 **옮겨 온 때**에 지금 key 를 얻었다(옮길 때 그때를 찍는다). 그 뒤 재사용
    A 가 잠깐 안 보여도 B 로 가지 않는다. `fold_into_reuse_made` — 재사용 A 에 같은 코드의 판이 이미 있어 접힌다(적대 검토 q16 — 변이
    「옮긴 판 · 별칭에 때를 안 찍음」)."""
    t = _tag()
    a, b, x = f"QA-{t}", f"QB-{t}", f"QX-{t}"
    wx = f"wx {t}"
    try:
        await _named(db, a)
        await _named(db, x)
        rx = _report(project=x, code="dv2")
        await _rev(db, rx, x, "dv2")
        assert (await onto.confirm_alias(db, alias=wx, key=x, by="t@x"))["ok"]
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        await _named(db, a, updated_at="T3")                                 # 허브가 A 를 다시 쓴다
        if shape == "fold_into_reuse_made":
            await _rev(db, _report(project=a, code="dv2"), a, "dv2")         # 재사용 A 의 같은 코드 판
        await _hub(db, onto.TYPE_TASK, {"key": x, "deleted": True, "merged_into": a, "updated_at": "T4"})
        moved = await onto.move_merged_task(db, x, by="admin@x")
        assert moved["ok"] and await _on(db, rx.id) == [f"{a}@dv2"], moved
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": a, "hidden": True, "updated_at": "T5"}])
        await onto.reflect_after_sync(db)
        assert await _on(db, rx.id) == [f"{a}@dv2"], "옮겨 온 판이 재사용 A 의 깜박임에 B 로 갔다"
        assert await _alias_key(db, wx) == a, "옮겨 온 별칭이 재사용 A 의 깜박임에 B 로 갔다"
    finally:
        await db.rollback()


async def test_the_boundary_of_the_time_rule(db):
    """경계 — 판이 지금 key 를 얻은 때(`keyed_at`)가 짝의 처음 받은 때와 **같으면** 남고(엄격한 앞), 1µs 앞이면 따라간다. `keyed_at` 이 비면
    만든 때(`synced_at`)로 본다(0034 를 올린 뒤 재기동 전에 옛 코드가 만든 판 — 적대 검토 q18)."""
    from datetime import timedelta
    t = _tag()
    a, b = f"QA-{t}", f"QB-{t}"
    try:
        await _named(db, a)
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _named(db, a, updated_at="T3")
        seen = (await _ledger_like(db, t))[a][1]
        reps = {c: _report(project=a, code=c) for c in ("dv1", "dv2", "dv3", "pv1")}
        for c, r in reps.items():
            await _rev(db, r, a, c)
        stamp = {"dv1": seen, "dv2": seen - timedelta(microseconds=1), "dv3": None, "pv1": None}
        made = {"dv3": seen - timedelta(seconds=5), "pv1": seen + timedelta(seconds=5)}
        for c in reps:
            await db.execute(update(OntoObject).where(OntoObject.type_slug == onto.TYPE_REVISION, OntoObject.key == f"{a}@{c}")
                             .values(keyed_at=stamp[c], **({"synced_at": made[c]} if c in made else {})))
        await onto.reflect_after_sync(db)
        where = {c: await _on(db, r.id) for c, r in reps.items()}
        assert where == {"dv1": [f"{a}@dv1"], "dv2": [f"{b}@dv2"], "dv3": [f"{b}@dv3"], "pv1": [f"{a}@pv1"]}, where
    finally:
        await db.rollback()


async def test_the_renames_of_one_type_do_not_leak_into_another(db):
    """짝의 꼴 — 같은 글자의 이름 바뀜이 다른 타입에서 일어나도 과제의 짝 · `renames` 에는 없다(적대 검토 p07 — 변이 「renames 가 타입을 안
    가린다」). 여럿을 한 번에 · 두 걸음 · 돌아옴 · 다시 바뀜의 처음 받은 때도 함께 본다."""
    t = _tag()
    k = lambda s: f"{s}-{t}"                                                    # noqa: E731
    other = f"rvq_{t[-10:]}"
    try:
        await _hub(db, onto.TYPE_TASK, {"key": k("M2"), "renamed_from": k("M1"), "previous_keys": [k("M0"), k("M1")], "updated_at": "T2"})
        first = await _ledger_like(db, t)
        assert {o: n for o, (n, _) in first.items()} == {k("M0"): k("M2"), k("M1"): k("M2")}, first
        await _hub(db, onto.TYPE_TASK, {"key": k("S1"), "renamed_from": k("S0"), "previous_keys": [k("S0")], "updated_at": "T2"})
        s1 = await _ledger_like(db, t)
        await _hub(db, onto.TYPE_TASK, {"key": k("S2"), "renamed_from": k("S1"), "previous_keys": [k("S0"), k("S1")], "updated_at": "T3"})
        s2 = await _ledger_like(db, t)
        assert s2[k("S0")] == (k("S2"), s1[k("S0")][1]) and s2[k("S1")][1] > s2[k("S0")][1], s2
        await _hub(db, other, {"key": k("O1"), "renamed_from": k("O0"), "previous_keys": [k("O0")], "updated_at": "T2"})
        assert k("O0") not in await _ledger_like(db, t)
        assert k("O0") not in await onto.renames(db, onto.TYPE_TASK, [k("O0")]), "다른 타입의 짝이 과제의 이름 바뀜으로 보였다"
        assert k("O0") in await onto.renames(db, other, [k("O0")])
    finally:
        await db.rollback()


async def test_a_retired_revision_revived_in_the_reuse_period_stays(db):
    """A → B 를 받고 허브가 A 를 다시 쓴 뒤(재사용 기간) 사람이 걷혀 있던 A@dv1 로 확정하면 판이 되살아난다 — 지금 생긴 판이라 재사용 A 의
    것이다. 다음 반영이 B 로 옮기지 않는다(적대 검토 h1 — 변이 「되살린 판에 때를 안 찍음」)."""
    t = _tag()
    a, b = f"HA-{t}", f"HB-{t}"
    try:
        await _named(db, a)
        r1 = _report(project=a, code="dv1")
        await _retired(db, r1, a, "dv1", "dv2")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await _named(db, a, label=f"다시 쓴 {a}", updated_at="T3")
        await onto.reflect_after_sync(db)
        r2 = _report(project=a, code="dv1")
        await _rev(db, r2, a, "dv1")
        await onto.reflect_after_sync(db)
        assert (await _on(db, r1.id), await _on(db, r2.id)) == ([f"{b}@dv2"], [f"{a}@dv1"]), "재사용 기간에 되살린 판이 따라갔다"
    finally:
        await db.rollback()


async def test_a_retired_revision_revived_while_the_old_name_resolves_to_the_rename_follows(db):
    """A → B 뒤 A 를 다시 쓴 행이 없다(옛 이름이 B 로 풀린다). 옛 이름 A 로 걷힌 판을 되살리면 읽기 ⓑ 대로 이름 바뀜의 것이다 — 다음 반영이
    B 로 옮긴다(적대 검토 h2 — 변이 「되살린 판을 keyed_now 대신 지금으로」)."""
    t = _tag()
    a, b = f"HA-{t}", f"HB-{t}"
    try:
        await _named(db, a)
        await _retired(db, _report(project=a, code="dv1"), a, "dv1", "dv2")
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        r2 = _report(project=a, code="dv1")
        await _rev(db, r2, a, "dv1")
        await onto.reflect_after_sync(db)
        assert await _on(db, r2.id) == [f"{b}@dv1"], "옛 이름이 B 로 풀리던 때 되살린 판이 A 에 남았다"
    finally:
        await db.rollback()


async def test_an_alias_rebound_onto_a_name_that_was_another_tasks_old_name_stays(db):
    """과제 2 가 B → X 로 바뀐 뒤 과제 1 이 A → B 로 바뀐다(B 는 과제 2 의 옛 이름이기도 하다). 반영 전에 사람이 A 에 붙은 별칭을 B(지금 과제
    1)로 다시 붙이면 그 별칭은 과제 1 의 것이다 — 반영이 B → X 짝으로 X 로 끌고 가지 않는다(적대 검토 h3 — 변이 「별칭 고쳐 붙이기에 때를
    안 찍음」)."""
    t = _tag()
    a, b, x = f"HA-{t}", f"HB-{t}", f"HX-{t}"
    w = f"hw {t}"
    try:
        await _named(db, a)
        await _named(db, b)
        assert (await onto.confirm_alias(db, alias=w, key=a, by="t@x"))["ok"]
        await _hub(db, onto.TYPE_TASK, {"key": x, "renamed_from": b, "previous_keys": [b], "updated_at": "T2"})
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T3"})
        assert (await onto.confirm_alias(db, alias=w, key=b, by="t@x"))["ok"]
        await onto.reflect_after_sync(db)
        assert await _alias_key(db, w) == b, "다시 붙인 별칭이 다른 과제의 옛 이름 짝으로 끌려갔다"
    finally:
        await db.rollback()


async def test_a_revision_folded_into_a_retired_one_on_another_tasks_old_name_stays(db):
    """과제 2 의 B@dv1 은 걷혀 있다. 과제 2 가 B → X 로 바뀌고(반영), 과제 1 이 A → B 로 바뀌면 A@dv1 이 걷힌 B@dv1 에 접혀 되살린다 — 되살린
    B@dv1 은 과제 1 의 판이다. 다음 반영이 B → X 짝으로 X 로 옮기지 않는다(적대 검토 h4 — 변이 「접혀 되살아난 판에 때를 안 찍음」)."""
    t = _tag()
    a, b, x = f"HA-{t}", f"HB-{t}", f"HX-{t}"
    try:
        await _named(db, a)
        await _named(db, b)
        rb = _report(project=b, code="dv1")
        await _retired(db, rb, b, "dv1", "dv2")
        r1 = _report(project=a, code="dv1")
        await _rev(db, r1, a, "dv1")
        await _hub(db, onto.TYPE_TASK, {"key": x, "renamed_from": b, "previous_keys": [b], "updated_at": "T2"})
        await onto.reflect_after_sync(db)
        await _hub(db, onto.TYPE_TASK, {"key": b, "renamed_from": a, "previous_keys": [a], "updated_at": "T3"})
        await onto.reflect_after_sync(db)
        assert (await _on(db, r1.id), await _on(db, rb.id)) == ([f"{b}@dv1"], [f"{x}@dv2"])
        await onto.reflect_after_sync(db)
        assert await _on(db, r1.id) == [f"{b}@dv1"], "접혀 되살아난 판이 다른 과제의 옛 이름 짝으로 끌려갔다"
    finally:
        await db.rollback()
