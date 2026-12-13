# 리포트 선을 고치는 길끼리 겹칠 때 — 리포트 행 잠금(FOR UPDATE)과 잠근 뒤 다시 읽기로 선이 둘이 되거나 끊은 기록이 지워지지 않는다(검토 R11 · R7 · R2)
"""받기 뒤 자동 잇기는 긴 트랜잭션이다(받은 것을 커밋한 뒤 잠금을 다시 걸고 리포트 전부를 본다). 그동안 사람이 같은 리포트를 손으로
확정하거나(PUT) 끊으면, 예전엔 잠금 없이 옛 선을 읽고 지우고 넣어서 —
  R11  리포트 하나가 두 판에 이어졌다(그 뒤 자동 잇기는 kept_manual 이라 영영 낫지 않았다)
  R7   끊기가 다른 트랜잭션이 지운 선을 고치려다 500(StaleDataError)이었다
  R2   기록을 본 직후 커밋된 끊기를 자동 잇기가 지우고 다시 이었다
이제 리포트 선을 고치는 모든 길이 리포트 행을 먼저 잠그고(id 차례) 잠근 뒤에 다시 읽는다. 겹친 쪽은 기다렸다가 그때의 상태로 한다.

두 세션을 실제로 겹친다(공유 dev DB) — 이 시험의 행만 만들고 치운다. 주인(`_owner`)을 만든 뒤의 준비는 모두 `try:` 안에서 한다 — 준비가
깨져도 `finally` 가 적어 둔 id 로 치워 아무것도 남기지 않는다(재검토 11-14 F-18). 기다림은 「1초 뒤에도 안 끝났다」 로 재거나(잠금이
있으면 상대가 커밋하기 전에는 끝날 수 없다) DB 가 보이는 기다림으로 잰다(`_waits_on` — 잠금이 없을 때의 답도 재는 길이에 달리지 않는다).
"""
from __future__ import annotations

import asyncio
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from sqlalchemy import delete, select, text

from app.database import SessionLocal
from app.models import ImpactReport, OntoAlias, OntoObject, OntoRelation, Session, SessionFile, User
from app.modules.ontology import services as onto
from app.runner import sp_core
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")


def _tag() -> str:
    return uuid.uuid4().hex[:16]            # 1초 안에 겹치지 않는다(ulid 앞자리는 시각이라 겹친다)


async def _owner(db):
    u = User(email=f"race_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"),
             is_active=True)
    db.add(u)
    await db.flush()
    sid = uuid.uuid4().hex[:26]
    db.add(Session(id=sid, user_id=u.id, name="race", storage_path=storage.session_rel_dir(u.id, sid)))
    await db.commit()
    return u.id, sid


async def _rep(db, uid: int, sid: str, *, project: str, code: str) -> str:
    rid = uuid.uuid4().hex[:26].upper()
    db.add(ImpactReport(id=rid, session_id=sid, user_id=uid, kind="sphere", n_cases=0,
                        eng_meta={"project": project, "dev_revision": {"code": code}}))
    await db.commit()
    return rid


async def _task(db, key: str, **props) -> None:
    await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": key, "label": f"과제 {key}", "status": "active",
                                                  "updated_at": "T1", "properties": props}])
    await db.commit()


async def _live(rid: str) -> list[str]:
    async with SessionLocal() as f:
        return sorted((await f.execute(select(OntoRelation.dst_key).where(
            OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
            OntoRelation.src_key == rid, OntoRelation.deleted.is_(False)))).scalars().all())


async def _marks(rid: str) -> list[str]:
    async with SessionLocal() as f:
        return sorted(m.dst_key for m in await onto.unlink_rows(f, rid))


async def _drop(uid: int, sid: str, keys=()) -> None:
    async with SessionLocal() as db:
        mine = (await db.execute(select(ImpactReport.id).where(ImpactReport.session_id == sid))).scalars().all()
        if mine:
            await db.execute(delete(OntoRelation).where(OntoRelation.src_type == onto.TYPE_REPORT,
                                                        OntoRelation.src_key.in_(mine)))
        for k in keys:
            await db.execute(delete(OntoRelation).where(OntoRelation.src_key.like(f"{k}@%")))
            await db.execute(delete(OntoRelation).where(OntoRelation.dst_key.like(f"{k}@%")))
            await db.execute(delete(OntoObject).where(OntoObject.key.like(f"{k}@%")))
            await db.execute(delete(OntoObject).where(OntoObject.key == k))
            await db.execute(delete(OntoAlias).where(OntoAlias.key == k))
        await db.execute(delete(ImpactReport).where(ImpactReport.session_id == sid))
        await db.execute(delete(SessionFile).where(SessionFile.session_id == sid))
        await db.execute(delete(Session).where(Session.id == sid))
        await db.execute(delete(User).where(User.id == uid))
        await db.commit()
    shutil.rmtree(storage.session_abs_dir(uid, sid), ignore_errors=True)


async def _open_auto_link(db, task: str, code: str, rid: str) -> None:
    """리포트는 인제스트 때 잇기로 「과제코드 글자 그대로의 판」 에 있고(그때는 허브가 모르던 이름이다 — 허브가 이미 아는 과제코드면
    처음부터 그 과제의 판에 잇는다, 11-12), 그 뒤 허브가 그 코드의 과제를 냈다 — 자동 잇기가 옮기고 **커밋 전**."""
    async with SessionLocal() as s:
        rep = await s.get(ImpactReport, rid)
        assert (await onto.link_from_eng_meta(s, rep))["ok"]
        await s.commit()
    await _task(db, task, task_code=code)
    got = await onto.auto_link_tasks(db, report_ids=[rid])
    assert got["linked"] == 1, got


async def _in_other_session(fn):
    async with SessionLocal() as other:
        try:
            res = await fn(other)
            await other.commit()
            return "ok", res
        except Exception as exc:                  # noqa: BLE001 — 깨지면 그 모양을 단언에 보인다
            await other.rollback()
            return "error", f"{type(exc).__name__}: {str(exc)[:200]}"


def _only_renames(monkeypatch, pairs: dict[str, str]) -> None:
    """받은 사본 전체 대신 이 시험의 과제 이름 바뀜만(공유 DB) — 층 2 가 짝을 읽는 두 자리(이름 풀기 `renamed_keys` · 옮길 것을 가르는
    `_task_renames`)를 함께 바꾼다. 처음 받은 때는 먼 뒤다 — 이 시험의 판은 모두 그 앞에 생겼다(이름 바뀜을 따라간다)."""
    far = datetime(9999, 1, 1, tzinfo=timezone.utc)

    async def renamed(_db, type_slug):
        return dict(pairs) if type_slug == onto.TYPE_TASK else {}

    async def task_renames(_db, keys=None):
        return {o: (n, far) for o, n in pairs.items() if keys is None or o in set(keys)}

    monkeypatch.setattr(onto, "renamed_keys", renamed)
    monkeypatch.setattr(onto, "_task_renames", task_renames)


async def _waits_on(holder, job) -> bool:
    """`job` 이 `holder`(커밋 전인 세션)가 쥔 잠금을 기다리는 것이 DB 에 보이면 True, 기다리지 않고 끝나면 False. 「1초 뒤」 와 달리 잠금이
    없을 때의 답(False)도 재는 길이에 달리지 않는다 — 끝날 때까지 본다. `pg_locks` 로 본다(`pg_stat_activity` 는 트랜잭션 안에서 처음
    읽은 때로 굳어, 쥔 쪽 세션에서는 그 뒤에 온 기다림이 안 보인다)."""
    waiting = text("select count(*) from pg_locks where not granted and pg_backend_pid() = any(pg_blocking_pids(pid))")
    for _ in range(600):                                          # 30초 — 기다림도 끝도 안 보일 때만 닿는 안전망
        if job.done():
            return False
        if (await holder.execute(waiting)).scalar():
            return True
        await asyncio.sleep(0.05)
    return False


async def test_a_session_delete_during_an_open_auto_link_round_waits_instead_of_deadlocking(db):
    """세션 지우기는 그 세션의 리포트 행을 id 차례로 잠근 뒤 지운다 — 자동 잇기 회차 · 받기 반영과 같은 차례다. 예전엔 연쇄(ON DELETE
    CASCADE)가 리포트를 힙 차례로 지워, 회차가 앞 리포트를 쥔 채 뒤 리포트를 기다리는 동안 지우기는 뒤 리포트를 쥔 채 앞 리포트를 기다려
    교착(40P01)했다 — 회차 전체가 되감기거나 세션 지우기가 500 이었다(재검토 11-14 F-03). 힙 차례를 id 차례와 거꾸로 넣어 잰다."""
    from app.modules.sessions import services as sess_svc
    uid, sid = await _owner(db)
    lo, hi = "0" + uuid.uuid4().hex[:25].upper(), "Z" + uuid.uuid4().hex[:25].upper()
    for rid in (hi, lo):                                          # 힙 차례 hi → lo · id 차례 lo → hi
        db.add(ImpactReport(id=rid, session_id=sid, user_id=uid, kind="sphere", n_cases=0))
        await db.commit()
    try:
        async with SessionLocal() as round_, SessionLocal() as sd:
            await onto.lock_reports(round_, [lo])                # 회차가 id 차례의 앞 리포트를 쥐었다
            job = asyncio.create_task(sess_svc.delete_session(sd, await sd.get(Session, sid)))
            assert await _waits_on(round_, job), "세션 지우기가 회차의 리포트를 기다리지 않았다"
            try:
                await onto.lock_reports(round_, [hi])            # 회차가 다음 리포트로 — 교착이면 여기나 지우기가 깨진다
                await round_.commit()
                second = "ok"
            except Exception as exc:  # noqa: BLE001 — 깨진 모양을 단언에 보인다
                await round_.rollback()
                second = f"{type(exc).__name__}: {str(exc)[:160]}"
            deleted = (await asyncio.gather(asyncio.wait_for(job, 60), return_exceptions=True))[0]
        assert second == "ok" and deleted is None, (second, deleted)
        async with SessionLocal() as f:
            assert (await f.execute(select(Session.id).where(Session.id == sid))).scalar_one_or_none() is None
    finally:
        await _drop(uid, sid)


async def test_a_hand_confirm_during_an_open_auto_link_waits_and_leaves_one_link(db):
    """R11 — 사람이 손으로 확정(PUT)하면 자동 잇기가 커밋할 때까지 기다렸다가 그때의 선을 떼고 잇는다. 선은 하나다."""
    t = _tag()
    task, code = f"RC-{t}", f"RCC-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project=code, code="dv1")
        await _open_auto_link(db, task, code, rid)

        async def confirm(other):
            rep = await other.get(ImpactReport, rid)
            return await onto.set_revision(other, rep, task_key=task, code="pv1", decided_by="kim@x", source="manual")

        job = asyncio.create_task(_in_other_session(confirm))
        await asyncio.sleep(1.0)
        blocked = not job.done()
        await db.commit()                                         # 자동 잇기가 끝난다
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, "사람의 확정이 커밋 전인 자동 잇기를 기다리지 않았다(리포트 행 잠금이 없다)"
        assert outcome[0] == "ok" and outcome[1]["ok"], outcome
        assert await _live(rid) == [f"{task}@pv1"], "리포트 하나가 두 판에 이어졌다"
    finally:
        await db.rollback()
        await _drop(uid, sid, [task, code])


async def test_an_unlink_during_an_open_auto_link_waits_and_records_no_500(db):
    """R7 — 끊기도 기다렸다가 그때 이어진 선(자동 잇기가 이은 것)을 끊고 기록한다. 예외가 아니다."""
    t = _tag()
    task, code = f"RU-{t}", f"RUC-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project=code, code="dv1")
        await _open_auto_link(db, task, code, rid)

        async def unlink(other):
            rep = await other.get(ImpactReport, rid)
            return await onto.unlink_revision(other, rep, by="kim@x")

        job = asyncio.create_task(_in_other_session(unlink))
        await asyncio.sleep(1.0)
        blocked = not job.done()
        await db.commit()
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, "끊기가 커밋 전인 자동 잇기를 기다리지 않았다"
        assert outcome[0] == "ok" and outcome[1]["ok"], f"끊기가 깨졌다: {outcome}"
        assert await _live(rid) == [] and await _marks(rid) == [f"{task}@dv1"], "끊은 기록이 그때 이어진 선을 가리키지 않는다"
        async with SessionLocal() as s:                           # 다음 자동 잇기도 다시 잇지 않는다
            again = await onto.auto_link_tasks(s, report_ids=[rid])
            await s.commit()
        assert (again["skipped_unlinked"], again["linked"]) == (1, 0), again
    finally:
        await db.rollback()
        await _drop(uid, sid, [task, code])


async def test_an_unlink_landing_after_the_auto_links_first_look_is_respected(db, monkeypatch):
    """R2 — 자동 잇기가 상태를 본(잠그기 전) 직후 사람이 끊고 커밋하면, 자동 잇기는 잠근 뒤 다시 읽어 그 끊음을 본다."""
    t = _tag()
    task, code = f"RL-{t}", f"RLC-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project=code, code="dv1")
        async with SessionLocal() as s:
            rep = await s.get(ImpactReport, rid)
            assert (await onto.link_from_eng_meta(s, rep))["ok"]
            await s.commit()
        await _task(db, task, task_code=code)
        real = onto._link_state
        fired = []

        async def look_then_owner_unlinks(sdb, ids):
            got = await real(sdb, ids)
            if not fired:                                         # 첫 번째 보기(잠그기 전) 직후 — 주인이 끊고 커밋한다
                fired.append(1)
                async with SessionLocal() as other:
                    rep2 = await other.get(ImpactReport, rid)
                    assert (await onto.unlink_revision(other, rep2, by="kim@x"))["ok"]
                    await other.commit()
            return got

        monkeypatch.setattr(onto, "_link_state", look_then_owner_unlinks)
        got = await onto.auto_link_tasks(db, report_ids=[rid])
        await db.commit()
        assert fired, "끊기가 끼어들지 않았다 — 시험이 틀렸다"
        assert (got["skipped_unlinked"], got["linked"]) == (1, 0), got
        assert await _live(rid) == [] and await _marks(rid) == [f"{code}@dv1"], "자동 잇기가 그새 끊은 기록을 지우고 다시 이었다"
    finally:
        await db.rollback()
        await _drop(uid, sid, [task, code])


async def test_a_same_value_meta_save_during_an_open_auto_link_waits_and_writes_nothing(db, monkeypatch):
    """값이 같은 메타 저장(바뀌는 열이 없어 제 UPDATE 로 리포트 행을 쥐지 않는다)의 잇기도 리포트 행을 **먼저** 잠그고 그 뒤에 선을
    읽는다 — 커밋 전인 자동 잇기를 기다렸다가 `already` 로 아무것도 쓰지 않는다. 읽은 뒤에 잠그면 자동 잇기 전의 선을 보고 `set_revision`
    으로 가서, 회차가 방금 이은 선의 `linked_at` 을 다시 찍는다(재검토 11-14 — 이 차례를 뒤집어도 빨개지는 시험이 없었다)."""
    from app.config import settings
    # 메타 저장의 잇기는 과제·개정 기능이 켜져 있을 때만 판정을 따른다 — 꺼져 있으면(이 박스는 허브 설정이 없다) 글자 그대로 잇는다
    monkeypatch.setattr(settings, "ontology", "1")
    t = _tag()
    task, code = f"RS-{t}", f"RSC-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project=code, code="dv1")
        await _open_auto_link(db, task, code, rid)
        line = select(OntoRelation.properties).where(
            OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
            OntoRelation.src_key == rid, OntoRelation.deleted.is_(False))
        made = (await db.execute(line)).scalar_one()              # 회차가 이은 선의 표시(커밋 전 — 회차의 트랜잭션에서 읽는다)

        async def save(other):                                    # 바뀌는 열이 없는 메타 저장이 하는 일은 이 잇기뿐이다
            return await onto.link_from_eng_meta(other, await other.get(ImpactReport, rid))

        job = asyncio.create_task(_in_other_session(save))
        blocked = await _waits_on(db, job)
        await db.commit()                                         # 자동 잇기가 끝난다
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, "값이 같은 메타 저장이 커밋 전인 자동 잇기를 기다리지 않았다"
        assert outcome == ("ok", {"ok": True, "key": f"{task}@dv1", "already": True}), outcome
        async with SessionLocal() as f:
            assert (await f.execute(line)).scalar_one() == made, "아무것도 안 쓴다던 저장이 회차가 이은 선의 표시를 다시 찍었다"
    finally:
        await db.rollback()
        await _drop(uid, sid, [task, code])


# ── 아직 없는 같은 판을 둘이 같은 순간 처음 만들 때(재검토 11-12 rr1) ─────────────────────────────────────
# 리포트 행 잠금은 리포트마다라 **다른 리포트 둘**이 같은 새 판을 만들면 서로 막지 않았다 — 둘째가 유일 제약
# (`uq_onto_objects_type_key`)에 걸려 인제스트는 리포트째 잃고(500 · HTML 고아), 손 확정은 500, 자동 잇기는 회차 전체가 되감겼다.
# 이제 판을 만들거나 고치는 길은 리포트 행 다음에 **판 이름 잠금**을 건다 — 둘째는 첫째가 끝날 때까지 기다렸다가 그 판을 쓴다.

async def _hold_new_revision(s, task: str, code: str, uid: int, sid: str) -> str:
    """다른 세션 `s` 가 리포트 A 를 새 판 task@code 에 잇고 **커밋하지 않은 채** 쥔다(인제스트 때 잇기 · 자동 잇기의 긴 트랜잭션). 세션은
    부르는 쪽이 열어 넘긴다 — 여기서 깨져도 부르는 쪽 `finally` 가 그 세션을 닫아, 쥔 것이 풀린 뒤에 치운다."""
    rid = uuid.uuid4().hex[:26].upper()
    s.add(ImpactReport(id=rid, session_id=sid, user_id=uid, kind="sphere", n_cases=0,
                       eng_meta={"project": task, "dev_revision": {"code": code}}))
    await s.commit()
    rep = await s.get(ImpactReport, rid)
    assert (await onto.link_from_eng_meta(s, rep))["ok"]
    return rid


async def test_an_ingest_linking_a_revision_another_transaction_is_creating_keeps_the_report(db):
    """인제스트 때 잇기가 같은 새 판을 만들던 트랜잭션과 겹쳐도 리포트는 남고 같은 판에 이어진다(예전엔 PendingRollbackError 로 통째로 잃었다)."""
    from app.modules.reports import services as rsvc
    t = _tag()
    task = f"RF-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        a_id = await _hold_new_revision(holder, task, "dv1", uid, sid)
        bid = uuid.uuid4().hex[:26].upper()

        async def ingest(other):
            other.add(ImpactReport(id=bid, session_id=sid, user_id=uid, kind="sphere", n_cases=0,
                                   eng_meta={"project": task, "dev_revision": {"code": "dv1"}}))
            await rsvc._link_revision(other, await other.get(ImpactReport, bid))   # ingest_report 의 차례 — 넣고 커밋 전에 잇기
            return "linked"

        job = asyncio.create_task(_in_other_session(ingest))
        await asyncio.sleep(1.0)
        blocked = not job.done()
        await holder.commit()                                    # 먼저 만든 쪽이 커밋한다
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, "같은 새 판을 만들던 트랜잭션을 기다리지 않았다"
        assert outcome == ("ok", "linked"), f"인제스트가 깨졌다 — 리포트를 잃는다: {outcome}"
        async with SessionLocal() as f:
            assert await f.get(ImpactReport, bid) is not None, "리포트가 남지 않았다"
        assert (await _live(a_id), await _live(bid)) == ([f"{task}@dv1"], [f"{task}@dv1"])
    finally:
        await holder.close()
        await _drop(uid, sid, [task])


async def test_a_hand_confirm_of_a_revision_another_transaction_is_creating_succeeds(db):
    """손 확정(PUT)이 같은 새 판을 만들던 트랜잭션과 겹치면 기다렸다가 200(예전엔 500)."""
    import httpx

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    task = f"RH-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        bid = await _rep(db, uid, sid, project="", code="")
        await _hold_new_revision(holder, task, "dv1", uid, sid)
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}

        async def put():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                         base_url="http://test") as c:
                return await c.put(f"/api/v1/reports/{bid}/revision", json={"task_key": task, "code": "dv1"},
                                   headers={"authorization": f"Bearer {security.create_access_token(uid)}"})

        job = asyncio.create_task(put())
        await asyncio.sleep(1.0)
        blocked = not job.done()
        await holder.commit()
        r = await asyncio.wait_for(job, 30)
        assert blocked, "같은 새 판을 만들던 트랜잭션을 기다리지 않았다"
        assert r.status_code == 200, r.text[:300]
        assert await _live(bid) == [f"{task}@dv1"]
    finally:
        await holder.close()
        await _drop(uid, sid, [task])


async def test_an_auto_link_round_with_a_colliding_new_revision_keeps_every_link(db, monkeypatch):
    """받기 뒤 자동 잇기 — 리포트 하나의 판이 다른 트랜잭션의 새 판과 겹쳐도 회차가 되감기지 않는다(다른 리포트까지 잃었다)."""
    from app.config import settings
    from app.worker import plm_sync
    monkeypatch.setattr(settings, "ontology", "1")              # 받기 뒤 잇기는 과제·개정 기능이 켜져 있을 때만 돈다
    t = _tag()
    task, other = f"RA-{t}", f"RB-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        await _task(db, task, task_code=f"RAC-{t}")
        await _task(db, other, task_code=f"RBC-{t}")
        early = await _rep(db, uid, sid, project=f"RBC-{t}", code="dv1")    # 따로 이을 수 있는 리포트
        late = await _rep(db, uid, sid, project=f"RAC-{t}", code="dv1")     # 겹치는 판(task@dv1)
        await _hold_new_revision(holder, task, "dv1", uid, sid)
        real = onto.auto_link_tasks

        async def yes(_db):
            return True

        monkeypatch.setattr(plm_sync, "try_lock", yes)
        monkeypatch.setattr(onto, "auto_link_tasks", lambda sdb, report_ids=None: real(sdb, report_ids=sorted([early, late])))

        async def round_():
            async with SessionLocal() as s3:
                return await plm_sync._link_tasks(s3)

        job = asyncio.create_task(round_())
        await asyncio.sleep(1.0)
        blocked = not job.done()
        await holder.commit()
        got = await asyncio.wait_for(job, 30)
        assert blocked, "같은 새 판을 만들던 트랜잭션을 기다리지 않았다"
        assert not got.get("error") and got["linked"] == 2, got
        assert (await _live(early), await _live(late)) == ([f"{other}@dv1"], [f"{task}@dv1"])
    finally:
        await holder.close()
        await _drop(uid, sid, [task, other, f"RAC-{t}", f"RBC-{t}"])


# ── 판 옮기기(허브 이름 바뀜 · 합침)도 잠근 뒤 다시 읽고 잠금 차례를 지킨다(재검토 11-12 rr6 · rr5) ─────────────────

async def test_a_move_waiting_on_a_hand_confirm_keeps_the_confirmed_revision_fields(db):
    """rr6 — 옮기기가 사람의 손 확정(커밋 전)을 기다렸으면 **그때의** 판 칸으로 옮긴다. 예전엔 기다리기 전에 읽은 판 객체로 덮어
    `rev_source` 가 되돌고 `decided_by` · `note` 가 사라졌다."""
    t = _tag()
    old, new = f"RM-{t}", f"RMN-{t}"
    uid, sid = await _owner(db)
    hand = SessionLocal()
    try:
        x = await _rep(db, uid, sid, project=old, code="dv1")
        async with SessionLocal() as s:                          # X 는 인제스트 때 잇기로 old@dv1(eng_meta)에 있다
            assert (await onto.link_from_eng_meta(s, await s.get(ImpactReport, x)))["ok"]
            await s.commit()
        assert (await onto.set_revision(hand, await hand.get(ImpactReport, x), task_key=old, code="dv1",
                                        decided_by="owner@x", note="사람이 본 판", source="manual"))["ok"]

        async def move(other):
            return await onto.move_task_revisions(other, old, new, by="admin@x", reason=onto.MOVE_MERGE)

        job = asyncio.create_task(_in_other_session(move))
        await asyncio.sleep(1.0)
        blocked = not job.done()
        await hand.commit()                                      # 주인의 손 확정이 굳는다
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, "옮기기가 커밋 전인 손 확정을 기다리지 않았다"
        assert outcome[0] == "ok" and outcome[1]["revisions"] == 1, outcome
        async with SessionLocal() as f:
            obj = (await f.execute(select(OntoObject).where(OntoObject.type_slug == onto.TYPE_REVISION,
                                                            OntoObject.key == f"{new}@dv1"))).scalar_one()
        p = obj.properties or {}
        assert (p.get("rev_source"), p.get("decided_by"), p.get("note")) == ("manual", "owner@x", "사람이 본 판"), \
            f"옮기기가 기다리기 전에 읽은 칸으로 판을 덮었다: {p}"
        assert await _live(x) == [f"{new}@dv1"]
    finally:
        await hand.close()
        await _drop(uid, sid, [old, new])


async def test_the_rename_loop_never_waits_on_a_report_while_holding_revisions_and_defers_that_task(db, monkeypatch):
    """rr5 — 이름 바뀜 옮기기(받기 뒤 층 2)는 과제마다 옮긴다. 앞 과제의 판을 쥔 채 뒤 과제에 그새 이어진 리포트를 기다리면, 그
    리포트를 쥐고 앞 판을 기다리는 손 확정과 교착했다. 이제 판 이름을 쥔 뒤에는 리포트를 기다리지 않고 그 과제를 미룬다(`deferred`) —
    다음 받기가 옮긴다."""
    t = _tag()
    old1, new1, old2, new2 = f"RD1-{t}", f"RN1-{t}", f"RD2-{t}", f"RN2-{t}"
    uid, sid = await _owner(db)
    try:
        a = await _rep(db, uid, sid, project="", code="")
        y = await _rep(db, uid, sid, project="", code="")
        z = await _rep(db, uid, sid, project="", code="")
        for rid, task in ((a, old1), (y, old2)):
            async with SessionLocal() as s:
                assert (await onto.set_revision(s, await s.get(ImpactReport, rid), task_key=task, code="dv1",
                                                decided_by="kim@x", source="manual"))["ok"]
                await s.commit()

        real = onto._reports_on
        side: dict = {}

        async def hooked(sdb, keys):
            # 뒤 과제 옮기기의 첫 보기(옛 key 와 옮겨 갈 key 를 함께 본다) — 앞 과제의 판 이름은 이미 쥐었다
            if list(keys) == [f"{old2}@dv1", f"{new2}@dv1"] and "t2" not in side:
                async with SessionLocal() as s:                  # Z 가 뒤 과제의 판에 이어진다(커밋)
                    assert (await onto.set_revision(s, await s.get(ImpactReport, z), task_key=old2, code="dv1",
                                                    decided_by="kim@x", source="manual"))["ok"]
                    await s.commit()

                async def hand(other):                           # 다른 사람 손: Z 를 쥐고 앞 과제의 판(옮기는 중)으로 확정
                    return await onto.set_revision(other, await other.get(ImpactReport, z), task_key=old1, code="dv1",
                                                   decided_by="lee@x", source="manual")
                side["t2"] = asyncio.create_task(_in_other_session(hand))
                await asyncio.sleep(0.7)
            return await real(sdb, keys)

        _only_renames(monkeypatch, {old1: new1, old2: new2})      # 받은 사본 전체 대신 이 시험의 이름 바뀜 둘만(공유 DB)
        monkeypatch.setattr(onto, "_reports_on", hooked)
        try:
            first = ("ok", await onto.reflect_after_sync(db))
            await db.commit()
        except Exception as exc:                                 # noqa: BLE001 — 깨지면 그 모양을 단언에 보인다
            await db.rollback()
            first = ("error", f"{type(exc).__name__}: {str(exc)[:200]}")
        second = await asyncio.wait_for(side["t2"], 30)
        assert first[0] == "ok", f"이름 바뀜 옮기기가 깨졌다(교착): {first}"
        assert second[0] == "ok" and second[1]["ok"], f"손 확정이 깨졌다(교착): {second}"
        assert (first[1]["renamed"], first[1]["deferred"]) == (1, 1), first[1]
        monkeypatch.setattr(onto, "_reports_on", real)
        again = await onto.reflect_after_sync(db)                # 다음 받기 — 미룬 과제를 옮긴다
        await db.commit()
        assert again["deferred"] == 0 and await _live(y) == [f"{new2}@dv1"], (again, await _live(y))
    finally:
        await db.rollback()
        await _drop(uid, sid, [old1, new1, old2, new2])


async def test_a_move_defers_when_a_report_linked_after_its_first_look_is_held_by_another_hand(db, monkeypatch):
    """옮기기는 판 이름을 쥔 뒤 그새 이어진 리포트(늦게 온 선)도 잠근다 — 판 이름을 쥐었으니 기다리지 않는다(NOWAIT). 그 리포트를 다른
    트랜잭션이 쥐고 있으면 아무것도 옮기지 않고 미룬다(`deferred`) — 놓인 뒤 다시 옮기면 늦게 온 선까지 간다. 이 잠금이 없으면 남이
    고치는 중인 리포트의 선을 그 밑에서 옮긴다(재검토 11-14 — 이 잠금을 빼도 빨개지는 시험이 없었다)."""
    t = _tag()
    old, new = f"RK-{t}", f"RKN-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        x = await _rep(db, uid, sid, project="", code="")
        z = await _rep(db, uid, sid, project="", code="")
        async with SessionLocal() as s:                          # X 는 old@dv1 에 있다(손 확정)
            assert (await onto.set_revision(s, await s.get(ImpactReport, x), task_key=old, code="dv1",
                                            decided_by="kim@x", source="manual"))["ok"]
            await s.commit()
        real, fired = onto.lock_revision_names, []

        async def late_line_then_held(sdb, keys, **kw):
            if not fired:                                        # 옮기기가 X 를 잠그고 판 이름을 잠그려는 바로 그때(한 번만)
                fired.append(1)
                async with SessionLocal() as s:                  # Z 가 그 판에 이어진다(커밋)
                    assert (await onto.set_revision(s, await s.get(ImpactReport, z), task_key=old, code="dv1",
                                                    decided_by="kim@x", source="manual"))["ok"]
                    await s.commit()
                await onto.lock_reports(holder, [z])             # 다른 손이 Z 를 쥔다(메타 고침 · 손 확정이 맨 먼저 하는 일 — 커밋 전)
            return await real(sdb, keys, **kw)

        monkeypatch.setattr(onto, "lock_revision_names", late_line_then_held)
        got = await onto.move_task_revisions(db, old, new, by="admin@x", reason=onto.MOVE_MERGE)
        await db.commit()
        assert fired, "늦게 온 선이 끼어들지 않았다 — 시험이 틀렸다"
        assert got["deferred"] and "고치는 중인 리포트" in got["detail"], f"남이 쥔 리포트의 선을 옮겼다 — {got}"
        assert (await _live(x), await _live(z)) == ([f"{old}@dv1"], [f"{old}@dv1"]), "미룬다면서 옮겼다"
        await holder.rollback()                                  # 그 손이 놓는다
        again = await onto.move_task_revisions(db, old, new, by="admin@x", reason=onto.MOVE_MERGE)
        await db.commit()
        assert not again["deferred"] and (await _live(x), await _live(z)) == ([f"{new}@dv1"], [f"{new}@dv1"]), again
    finally:
        await db.rollback()
        await holder.close()
        await _drop(uid, sid, [old, new])


async def test_the_rename_round_waits_for_a_hand_holding_a_later_tasks_report_and_moves_every_task(db, monkeypatch):
    """이름 바뀜 옮기기(받기 뒤 층 2)는 옮길 선이 달린 리포트 행을 과제를 옮기기 **전에 한꺼번에** 잠근다 — 아직 판 이름을 쥐지 않아
    기다려도 된다. 뒤 과제의 리포트를 다른 트랜잭션이 쥐고 있으면 한도(`REFLECT_LOCK_TIMEOUT` — 10초, 사용자 결정 12-03 P-03) 안에서
    기다렸다가 과제를 다 옮긴다. 이 잠금이 없으면 앞 과제의 판 이름을 쥔 뒤에야 그 리포트를 만나, 기다리지 못하고 뒤 과제를 다음 받기로
    미룬다(재검토 11-14 — 이 잠금을 빼도 빨개지는 시험이 없었다). 한도를 넘기면 미루는 것은 다음 시험이 잰다."""
    t = _tag()
    old1, new1, old2, new2 = f"RP1-{t}", f"RQ1-{t}", f"RP2-{t}", f"RQ2-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        a = await _rep(db, uid, sid, project="", code="")
        y = await _rep(db, uid, sid, project="", code="")
        for rid, task in ((a, old1), (y, old2)):
            async with SessionLocal() as s:
                assert (await onto.set_revision(s, await s.get(ImpactReport, rid), task_key=task, code="dv1",
                                                decided_by="kim@x", source="manual"))["ok"]
                await s.commit()

        _only_renames(monkeypatch, {old1: new1, old2: new2})      # 받은 사본 전체 대신 이 시험의 이름 바뀜 둘만(공유 DB)
        await onto.lock_reports(holder, [y])                     # 다른 손이 뒤 과제의 리포트를 쥔다(커밋 전)
        job = asyncio.create_task(_in_other_session(onto.reflect_after_sync))
        blocked = await _waits_on(holder, job)
        await holder.rollback()                                  # 그 손이 놓는다
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, "이름 바뀜 옮기기가 뒤 과제의 리포트를 쥔 손을 기다리지 않았다"
        assert outcome[0] == "ok" and (outcome[1]["renamed"], outcome[1]["deferred"]) == (2, 0), outcome
        assert (await _live(a), await _live(y)) == ([f"{new1}@dv1"], [f"{new2}@dv1"])
    finally:
        await holder.close()
        await _drop(uid, sid, [old1, new1, old2, new2])


async def test_the_rename_round_defers_every_task_when_a_hand_holds_a_report_past_the_bound(db, monkeypatch):
    """사용자 결정 12-03 P-03 — 층 2 반영이 옮길 선의 리포트 행을 먼저 잠그며 기다리는 것은 한도(`REFLECT_LOCK_TIMEOUT`)까지다. 넘기면
    이번 받기의 이름 바뀜 옮기기를 통째로 미룬다(`deferred` = 과제 수 · 아무것도 옮기지 않는다) — 받기 잠금을 쥔 채 끝없이 기다려 그동안
    반입 뒤 잇기 · 일괄 적용 · 합친 과제 옮기기가 모두 busy 였다. 손이 놓은 뒤 다음 반영이 다 옮긴다. 한도는 시험에서 줄인다.
    미룬 수는 이번 받기에서 옮길 것이 있던 과제만 센다 — 이미 다 옮긴 옛 이름 바뀜(RP0 → RQ0)까지 세어 알림이 부풀었다(최종 검토 12-04)."""
    t = _tag()
    old1, new1, old2, new2 = f"RP1-{t}", f"RQ1-{t}", f"RP2-{t}", f"RQ2-{t}"
    old0, new0 = f"RP0-{t}", f"RQ0-{t}"                          # 옮길 것이 남지 않은 옛 이름 바뀜
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        a = await _rep(db, uid, sid, project="", code="")
        y = await _rep(db, uid, sid, project="", code="")
        for rid, task in ((a, old1), (y, old2)):
            async with SessionLocal() as s:
                assert (await onto.set_revision(s, await s.get(ImpactReport, rid), task_key=task, code="dv1",
                                                decided_by="kim@x", source="manual"))["ok"]
                await s.commit()

        _only_renames(monkeypatch, {old0: new0, old1: new1, old2: new2})      # 이 시험의 이름 바뀜 셋만(공유 DB)
        monkeypatch.setattr(onto, "REFLECT_LOCK_TIMEOUT", "300ms")
        await onto.lock_reports(holder, [y])                     # 다른 손이 뒤 과제의 리포트를 쥔다(커밋 전) — 한도보다 오래
        outcome = await asyncio.wait_for(_in_other_session(onto.reflect_after_sync), 30)
        assert outcome[0] == "ok" and (outcome[1]["renamed"], outcome[1]["deferred"]) == (0, 2), outcome
        assert "bridge_ends_error" not in outcome[1], outcome          # 이 시험엔 다리 끝이 없다
        assert (await _live(a), await _live(y)) == ([f"{old1}@dv1"], [f"{old2}@dv1"]), "미룬 받기가 옮겼다"
        await holder.rollback()                                  # 그 손이 놓는다 — 다음 반영이 다 옮긴다
        again = await asyncio.wait_for(_in_other_session(onto.reflect_after_sync), 30)
        assert again[0] == "ok" and (again[1]["renamed"], again[1]["deferred"]) == (2, 0), again
        assert (await _live(a), await _live(y)) == ([f"{new1}@dv1"], [f"{new2}@dv1"])
    finally:
        await holder.close()
        await _drop(uid, sid, [old1, new1, old2, new2])


async def test_the_rename_round_does_not_wait_on_a_report_linked_after_its_first_lock_and_a_session_delete_goes_through(
        db, monkeypatch):
    """최종 검토 12-04 — 층 2 반영은 옮길 선의 리포트 행을 한꺼번에 먼저 잠근다(id 차례). 그 뒤 옮기기(`move_task_revisions`)가 그새 같은 판에
    이어진 리포트까지 다시 잠그는데, 예전엔 그것을 **기다렸다**(아직 판 이름을 쥐지 않아서). 늦게 온 리포트(lo)의 id 가 먼저 쥔 것(hi)보다
    작으면 id 차례가 깨진다 — 세션 지우기가 세션 → lo 를 쥐고 hi 를 기다리는 동안 반영이 hi 를 쥐고 lo 를 기다려 교착했다(40P01 — 무작위
    겹치기 약 1000 회에 6 ~ 7). 이제 첫 잠금 뒤에 아직 안 쥔 리포트는 기다리지 않고 그 과제를 미룬다(늦은 리포트와 같은 길 — `deferred`).
    세션 지우기는 반영이 끝난 뒤 그대로 지운다."""
    from sqlalchemy.exc import DBAPIError

    from app.modules.sessions import services as ssvc
    t = _tag()
    old, new = f"DLK-{t}", f"DLK2-{t}"
    uid, sid = await _owner(db)
    try:
        await _task(db, old, task_code=f"C-{t}")
        lo, hi = sorted([await _rep(db, uid, sid, project=old, code="dv1") for _ in range(2)])
        async with SessionLocal() as s:                          # hi 만 old@dv1 에 있다(손 확정)
            assert (await onto.set_revision(s, await s.get(ImpactReport, hi), task_key=old, code="dv1",
                                            source="manual", decided_by="kim@x"))["ok"]
            await s.commit()
        first_lock_done, go = asyncio.Event(), asyncio.Event()
        real_move = onto.move_task_revisions

        async def paused_move(sdb, *a, **k):                     # 반영의 첫 잠금(hi) 뒤 · 옮기기 앞에서 멈춘다
            first_lock_done.set()
            await go.wait()
            return await real_move(sdb, *a, **k)

        monkeypatch.setattr(onto, "move_task_revisions", paused_move)
        out: dict = {}

        async def reflect():
            async with SessionLocal() as s:
                try:
                    await sp_core.save_rows(s, onto.TYPE_TASK, [{"key": new, "label": new, "status": "active",
                                                                 "updated_at": "T2", "renamed_from": old,
                                                                 "previous_keys": [old], "properties": {}}])
                    out["reflect"] = await onto.reflect_after_sync(s)
                except DBAPIError as exc:
                    out["reflect"] = f"db:{getattr(exc.orig, 'sqlstate', None)}"
                finally:
                    await s.rollback()                           # 이 이름 바뀜은 남기지 않는다(공유 DB) — 잠금만 겹친다

        async def delete_session():
            async with SessionLocal() as s:
                try:
                    await ssvc.delete_session(s, await s.get(Session, sid))
                    out["delete"] = "ok"
                except DBAPIError as exc:
                    await s.rollback()
                    out["delete"] = f"db:{getattr(exc.orig, 'sqlstate', None)}"

        tr = asyncio.create_task(reflect())
        await asyncio.wait_for(first_lock_done.wait(), 15)       # 반영이 hi 를 쥐었다
        async with SessionLocal() as s:                          # 그사이 lo 가 같은 옛 판에 이어진다(손 확정 · 커밋)
            assert (await onto.set_revision(s, await s.get(ImpactReport, lo), task_key=old, code="dv1",
                                            source="manual", decided_by="lee@x"))["ok"]
            await s.commit()
        td = asyncio.create_task(delete_session())               # 세션 → lo(잡음) → hi(반영이 쥠 — 기다림)
        async with SessionLocal() as probe:
            for _ in range(200):                                 # 세션 지우기가 hi 를 기다리는 것이 DB 에 보일 때까지(10초 안전망)
                if (await probe.execute(text(
                        "select count(*) from pg_locks l join pg_stat_activity a on a.pid = l.pid "
                        "where not l.granted and a.query ilike '%impact_reports.session_id%for update%'"))).scalar():
                    break
                await asyncio.sleep(0.05)
            await probe.rollback()
        go.set()                                                 # 옮기기가 {lo, hi} 를 다시 잠근다 — lo 는 세션 지우기가 쥐었다
        await asyncio.wait_for(asyncio.gather(tr, td), 60)
        assert out["delete"] == "ok", f"세션 지우기가 교착의 희생이 됐다: {out}"
        assert isinstance(out["reflect"], dict), f"반영이 교착의 희생이 됐다: {out}"
        assert (out["reflect"]["deferred"], out["reflect"]["revisions"]) == (1, 0), out["reflect"]
    finally:
        await _drop(uid, sid, [old, new])


async def test_the_rename_round_locks_a_report_whose_unlink_record_it_moves(db, monkeypatch):
    """최종 검토 12-04 — 이름 바뀜 옮기기는 사람이 끊은 기록(끊은 표시를 단 선)도 같은 판을 따라 옮긴다(`_repoint`). 예전엔 잠그는 리포트를
    살아 있는 선으로만 모아(`_reports_on`) 기록만 가진 리포트는 잠그지 않았다 — 옮기는 사이 사람이 그 리포트를 다시 확정해 기록을 지우면
    반영이 StaleDataError 로 깨져 그 받기의 층 2 반영 전체가 되돌아갔다. 이제 기록을 가진 리포트도 잠근다 — 다시 확정은 반영이 끝나기를
    기다렸다가 그때의 상태로 한다."""
    t = _tag()
    old, new = f"MRK-{t}", f"MRK2-{t}"
    uid, sid = await _owner(db)
    try:
        await _task(db, old, task_code=f"C-{t}")
        ru = await _rep(db, uid, sid, project=old, code="dv1")
        rl = await _rep(db, uid, sid, project=old, code="dv1")
        async with SessionLocal() as s:
            for rid in (ru, rl):
                assert (await onto.set_revision(s, await s.get(ImpactReport, rid), task_key=old, code="dv1",
                                                source="manual", decided_by="kim@x"))["ok"]
            assert (await onto.unlink_revision(s, await s.get(ImpactReport, ru), by="kim@x"))["ok"]
            await s.commit()
        assert await _marks(ru) == [f"{old}@dv1"]
        paused, go = asyncio.Event(), asyncio.Event()
        real_same = onto._same_edge

        async def same_edge(sdb, row, src, dst):                 # 반영이 끊은 기록을 옮기려는 바로 그때 멈춘다
            if row.deleted and not paused.is_set():
                paused.set()
                await go.wait()
            return await real_same(sdb, row, src, dst)

        monkeypatch.setattr(onto, "_same_edge", same_edge)
        out: dict = {}

        async def reflect():
            async with SessionLocal() as s:
                try:
                    await sp_core.save_rows(s, onto.TYPE_TASK, [{"key": new, "label": new, "status": "active",
                                                                 "updated_at": "T2", "renamed_from": old,
                                                                 "previous_keys": [old], "properties": {}}])
                    out["reflect"] = await onto.reflect_after_sync(s)
                except Exception as exc:                         # noqa: BLE001 — 깨지면 그 모양을 단언에 보인다
                    out["reflect"] = f"{type(exc).__name__}: {str(exc)[:160]}"
                finally:
                    await s.rollback()                           # 이 이름 바뀜은 남기지 않는다(공유 DB)

        async def relink(other):                                 # 사람이 끊은 리포트를 다른 판으로 다시 확정 — 끊은 기록을 지운다
            return await onto.set_revision(other, await other.get(ImpactReport, ru), task_key=old, code="dv2",
                                           source="manual", decided_by="lee@x")

        tr = asyncio.create_task(reflect())
        await asyncio.wait_for(paused.wait(), 15)
        th = asyncio.create_task(_in_other_session(relink))
        done, _ = await asyncio.wait({th}, timeout=1.0)          # 잠갔으면 반영이 끝나기 전에는 끝날 수 없다
        go.set()
        await asyncio.wait_for(asyncio.gather(tr, th), 30)
        assert isinstance(out["reflect"], dict), f"반영이 깨졌다: {out}"
        assert not done, "다시 확정이 반영이 옮기는 중인 끊은 기록의 리포트를 기다리지 않았다"
        assert th.result()[0] == "ok" and th.result()[1]["ok"], th.result()
        assert (await _live(ru), await _marks(ru)) == ([f"{old}@dv2"], []), "다시 확정이 반영 뒤의 상태로 하지 않았다"
    finally:
        await _drop(uid, sid, [old, new])


# ── 기계 판에 손 확정 — 그 판에 옛 선으로 얹힌 남의 리포트도 잠근다(재검토 11-15 RF-B-1) ────────────

async def _unstamp(*rids: str) -> None:
    """이 리포트들의 살아 있는 선을 운영 main 이 이은 꼴(누가 이었는지 안 적힌 선)로 만든다."""
    async with SessionLocal() as s:
        for e in (await s.execute(select(OntoRelation).where(
                OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
                OntoRelation.src_key.in_(rids), OntoRelation.deleted.is_(False)))).scalars():
            e.properties = None
        await s.commit()


async def _stamps(*rids: str) -> list:
    """리포트마다 살아 있는 선의 `link_source` — 표시 없는 선은 None, 선이 없으면 "no line"."""
    async with SessionLocal() as f:
        rows = (await f.execute(select(OntoRelation.src_key, OntoRelation.properties).where(
            OntoRelation.relation == onto.REL_MEASURED, OntoRelation.src_type == onto.TYPE_REPORT,
            OntoRelation.src_key.in_(rids), OntoRelation.deleted.is_(False)))).all()
    got = {src: (props or {}).get("link_source") for src, props in rows}
    return [got.get(r, "no line") for r in rids]


async def _rev_source(key: str):
    async with SessionLocal() as f:
        props = (await f.execute(select(OntoObject.properties).where(
            OntoObject.type_slug == onto.TYPE_REVISION, OntoObject.key == key))).scalar_one()
    return (props or {}).get("rev_source")


async def test_a_hand_confirm_on_a_machine_revision_waits_for_a_hand_holding_another_old_line_report(db):
    """기계 판에 손으로 확정하면 그 판에 옛 선(누가 이었는지 안 적힌 선)으로 얹힌 남의 리포트 행도 **제 리포트와 한 문장으로** 잠근다 —
    아직 판 이름을 쥐지 않아 기다려도 된다. 그 리포트를 다른 손이 쥐고 있으면 기다렸다가 그 선에 기계가 이었다고 적고 확정한다. 한
    문장으로 잠그지 않으면 판 이름을 쥔 뒤에야 그 리포트를 만나, 기다리지 못하고 거절한다(재검토 11-15 RF-B-1)."""
    t = _tag()
    task = f"RH-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        me = await _rep(db, uid, sid, project=task, code="dv1")
        old = await _rep(db, uid, sid, project=task, code="dv1")
        for rid in (me, old):                                    # 둘 다 기계가 task@dv1 에 이었다
            async with SessionLocal() as s:
                assert (await onto.link_from_eng_meta(s, await s.get(ImpactReport, rid)))["ok"]
                await s.commit()
        await _unstamp(me, old)                                  # 운영 main 이 이은 선 — 표시가 없다

        async def confirm(other):
            return await onto.set_revision(other, await other.get(ImpactReport, me), task_key=task, code="dv1",
                                           decided_by="kim@x", source="manual")

        await onto.lock_reports(holder, [old])                   # 다른 손이 남의 리포트를 쥔다(메타 고침이 맨 먼저 하는 일 — 커밋 전)
        job = asyncio.create_task(_in_other_session(confirm))
        blocked = await _waits_on(holder, job)
        await holder.rollback()                                  # 그 손이 놓는다
        outcome = await asyncio.wait_for(job, 30)
        assert blocked, f"손 확정이 그 판의 다른 옛 선 리포트를 쥔 손을 기다리지 않았다 — {outcome}"
        assert outcome[0] == "ok" and outcome[1]["ok"], outcome
        assert await _stamps(me, old) == ["manual", "eng_meta"], "남의 옛 선이 사람 선으로 굳었다"
        assert await _rev_source(f"{task}@dv1") == "manual"
        assert (await _live(me), await _live(old)) == ([f"{task}@dv1"], [f"{task}@dv1"])
    finally:
        await holder.close()
        await _drop(uid, sid, [task])


@pytest.mark.parametrize("via", ["service", "route"])
async def test_a_hand_confirm_on_a_machine_revision_is_busy_when_a_late_old_line_report_is_held(db, monkeypatch, via):
    """손 확정이 제 리포트를 잠근 뒤 · 판 이름을 쥐기 전에 그 판에 옛 선이 하나 더 얹히면(이름 바뀜 옮기기가 그렇게 얹는다) 판 이름을 쥔
    뒤 그 리포트를 기다리지 않고 잠근다. 다른 손이 쥐고 있으면 **아무것도 쓰지 않고** `busy` 로 거절한다(라우트는 409) — 끊은 기록도
    그대로다. 그 손이 놓은 뒤 다시 확정하면 그 선에 기계가 이었다고 적고 확정한다(재검토 11-15 RF-B-1)."""
    import httpx

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    task = f"RI-{t}"
    uid, sid = await _owner(db)
    holder = SessionLocal()
    try:
        me = await _rep(db, uid, sid, project=task, code="dv1")
        z = await _rep(db, uid, sid, project=task, code="dv1")
        async with SessionLocal() as s:                          # 내 리포트는 기계가 task@dv1 에 이었다가 사람이 끊었다(기록이 남는다)
            rep = await s.get(ImpactReport, me)
            assert (await onto.link_from_eng_meta(s, rep))["ok"]
            assert (await onto.unlink_revision(s, rep, by="kim@x"))["ok"]
            await s.commit()
        real, fired = onto.lock_revision_names, []

        async def late_line_then_held(sdb, keys, **kw):
            if not fired:                                        # 손 확정이 제 리포트를 잠그고 판 이름을 잠그려는 바로 그때(한 번만)
                fired.append(1)
                async with SessionLocal() as s:                  # Z 가 그 판에 얹힌다(커밋) — 표시 없는 옛 선으로
                    assert (await onto.link_from_eng_meta(s, await s.get(ImpactReport, z)))["ok"]
                    await s.commit()
                await _unstamp(z)
                await onto.lock_reports(holder, [z])             # 다른 손이 Z 를 쥔다(커밋 전)
            return await real(sdb, keys, **kw)

        monkeypatch.setattr(onto, "lock_revision_names", late_line_then_held)
        if via == "route":
            app = create_app()
            app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                         base_url="http://test") as c:
                r = await c.put(f"/api/v1/reports/{me}/revision", json={"task_key": task, "code": "dv1"},
                                headers={"authorization": f"Bearer {security.create_access_token(uid)}"})
            assert r.status_code == 409 and "busy" in r.text and "고치는 중인 리포트" in r.text, (r.status_code, r.text[:300])
        else:
            got = await onto.set_revision(db, await db.get(ImpactReport, me), task_key=task, code="dv1",
                                          decided_by="kim@x", source="manual")
            await db.commit()                                    # 거절은 쓰기 앞이다 — 굳혀도 남는 것이 없어야 한다
            assert (got.get("ok"), got.get("error")) == (False, "busy") and "고치는 중인 리포트" in got["detail"], got
        assert fired, "늦게 온 선이 끼어들지 않았다 — 시험이 틀렸다"
        assert await _marks(me) == [f"{task}@dv1"], "거절하면서 끊은 기록을 지웠다"
        assert (await _live(me), await _stamps(z), await _rev_source(f"{task}@dv1")) == ([], [None], "eng_meta"), \
            "거절하면서 뭔가 썼다"
        await holder.rollback()                                  # 그 손이 놓는다
        async with SessionLocal() as s:
            again = await onto.set_revision(s, await s.get(ImpactReport, me), task_key=task, code="dv1",
                                            decided_by="kim@x", source="manual")
            await s.commit()
        assert again["ok"], again
        assert (await _marks(me), await _live(me)) == ([], [f"{task}@dv1"])
        assert await _stamps(me, z) == ["manual", "eng_meta"], "남의 옛 선이 사람 선으로 굳었다"
        assert await _rev_source(f"{task}@dv1") == "manual"
    finally:
        await db.rollback()
        await holder.close()
        await _drop(uid, sid, [task])


# ── 지우기와 겹친 손 확정(재검토 11-12) ─────────────────────────────────────────────────────────────

async def test_a_hand_confirm_racing_a_report_delete_is_a_404_and_leaves_no_line(db, monkeypatch):
    """손 확정(PUT)이 리포트를 읽은 뒤 그 리포트가 지워지면, 잠글 행이 없어 지나가던 `lock_reports` 뒤에 선을 넣어 지운 리포트의 선이
    남았다(0019 트리거는 지울 때 한 번 돈다). 이제 잠근 뒤 리포트 행이 없으면 `report_gone` — 라우트는 404 다."""
    import httpx

    from app.main import create_app
    from app.modules.ontology.routes import require_ontology
    t = _tag()
    task = f"RG-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project="", code="")
        real = onto.lock_reports
        fired = []

        async def delete_first(sdb, ids):
            if rid in {str(i) for i in ids} and not fired:      # PUT 이 리포트를 읽은 뒤 · 잠그기 전에 주인이 지운다(커밋)
                fired.append(1)
                async with SessionLocal() as other:
                    await other.execute(delete(ImpactReport).where(ImpactReport.id == rid))
                    await other.commit()
            return await real(sdb, ids)

        monkeypatch.setattr(onto, "lock_reports", delete_first)
        app = create_app()
        app.dependency_overrides[require_ontology] = lambda: {"enabled": True, "reason": None}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            r = await c.put(f"/api/v1/reports/{rid}/revision", json={"task_key": task, "code": "dv1"},
                            headers={"authorization": f"Bearer {security.create_access_token(uid)}"})
        assert fired, "지우기가 끼어들지 않았다 — 시험이 틀렸다"
        assert r.status_code == 404 and "report_gone" in r.text, (r.status_code, r.text[:300])
        assert await _live(rid) == [], "지운 리포트의 선이 남았다"
    finally:
        await _drop(uid, sid, [task])


async def test_a_meta_save_racing_a_report_delete_is_a_404(db, monkeypatch):
    """메타 저장(PATCH /reports/{id})이 리포트를 읽은 뒤 그 리포트가 지워지면 예전엔 쓰기가 StaleDataError(0 행)로 깨져 일반 500 이었다
    (재검토 11-14 F-10 · 기계 잇기 둘 P6 — main 에도 있던 것). 이제 저장은 리포트 행을 먼저 잠그고, 잠글 행이 없으면 404 다."""
    import httpx

    from app.main import create_app
    from app.modules.reports import services as rsvc
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project="P0", code="dv1")
        real = rsvc.update_report_meta

        async def delete_first(sdb, report, **kw):
            async with SessionLocal() as other:                  # 라우트가 리포트를 읽은 뒤 · 쓰기 전에 주인이 지운다(커밋)
                await other.execute(delete(ImpactReport).where(ImpactReport.id == rid))
                await other.commit()
            return await real(sdb, report, **kw)
        monkeypatch.setattr(rsvc, "update_report_meta", delete_first)
        app = create_app()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                     base_url="http://test") as c:
            r = await c.patch(f"/api/v1/reports/{rid}", json={"label": "새 이름", "dev_rev": "dv2"},
                              headers={"authorization": f"Bearer {security.create_access_token(uid)}"})
        assert r.status_code == 404, (r.status_code, r.text[:300])
        assert await _live(rid) == [], "지운 리포트의 선이 남았다"
    finally:
        await _drop(uid, sid)


async def test_a_meta_save_whose_report_is_deleted_right_after_its_commit_is_a_404_not_a_500(db, monkeypatch):
    """최종 검토 12-04 — 메타 저장은 굳힌 뒤 리포트를 다시 읽어 돌려준다. 굳힌 직후 · 다시 읽기 전에 그 리포트가 지워지면 예전엔 다시 읽기가
    InvalidRequestError(「Could not refresh instance」)로 깨져 일반 500 이었다(저장은 굳었다 — 무작위 겹치기 1000 회에 한 번). 이제 그때
    리포트가 없으면 `ReportGone`(→ 404 「그사이 지워졌다」 — 라우트) 이다. 리포트가 있는 여느 저장은 그대로 고친 리포트를 돌려준다."""
    from app.modules.reports import bridges
    from app.modules.reports import services as rsvc
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project="P0", code="dv1")
        async with SessionLocal() as s:
            real_commit = s.commit

            async def commit_then_delete():
                await real_commit()
                async with SessionLocal() as other:              # 굳힌 직후 · 다시 읽기 전에 주인이 지운다(커밋)
                    await other.execute(delete(ImpactReport).where(ImpactReport.id == rid))
                    await other.commit()
            monkeypatch.setattr(s, "commit", commit_then_delete)
            with pytest.raises(bridges.ReportGone):
                await rsvc.update_report_meta(s, await s.get(ImpactReport, rid), label="새 이름")
        rid2 = await _rep(db, uid, sid, project="P0", code="dv1")
        async with SessionLocal() as s:
            got = await rsvc.update_report_meta(s, await s.get(ImpactReport, rid2), label="또 새 이름")
            assert got.label == "또 새 이름"
    finally:
        await _drop(uid, sid)


async def test_two_overlapping_meta_saves_end_on_the_later_one_over_the_earlier(db):
    """한 리포트의 메타 저장 둘이 겹치면(둘 다 저장 전에 리포트를 읽었다) 뒤의 저장은 앞 저장이 굳힌 메타 위에 제 칸만 고치고, 선은 그
    결과(합친 메타)를 따른다. 예전엔 뒤의 저장이 읽어 둔 옛 메타로 앞 저장의 과제명을 덮고 그 옛 이름으로 선을 옮겼다(기계 잇기 둘 발견 7
    — 다음 자동 잇기 회차까지 메타와 선이 어긋났다). 허브가 모르는 이름이라 선은 글자 그대로의 판이다."""
    from app.modules.reports import services as rsvc
    t = _tag()
    p0, p1 = f"MO0-{t}", f"MO1-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project=p0, code="dv1")
        async with SessionLocal() as a, SessionLocal() as b:
            rb = await b.get(ImpactReport, rid)                  # 뒤의 저장이 먼저 읽어 둔 리포트(옛 메타)
            await b.commit()
            ra = await a.get(ImpactReport, rid)
            await rsvc.update_report_meta(a, ra, project=p1)     # 앞 저장 — 과제명을 바꾸고 굳힌다
            await rsvc.update_report_meta(b, rb, dev_rev="dv2")  # 뒤 저장 — 판만 바꾼다
        async with SessionLocal() as f:
            em = (await f.execute(select(ImpactReport.eng_meta).where(ImpactReport.id == rid))).scalar_one()
        assert (em.get("project"), em.get("dev_revision", {}).get("code")) == (p1, "dv2"), em
        assert await _live(rid) == [f"{p1}@dv2"], "선이 합친 메타를 따르지 않는다"
    finally:
        await _drop(uid, sid, [p0, p1])


async def test_two_overlapping_hand_confirms_cannot_commit_a_supersedes_cycle(db):
    """손 확정 둘이 겹치면 — 리포트 1 을 X@dv1(앞 판 X@pv1)로, 리포트 2 를 X@pv1(앞 판 X@dv1)로 — 서로 다른 리포트 · 판 이름을 잠가 아무것도
    둘을 줄 세우지 않았고, 순환 검사가 상대의 굳지 않은 선을 못 봐 둘 다 ok 로 고리가 굳었다(재검토 11-14 F-11 — main 에도 있던 것). 이제
    앞 판을 적는 확정은 앞 판 줄 잠금(판 이름 다음)을 쥐고 검사한다 — 뒤의 확정은 앞 것이 굳을 때까지 기다렸다가 `cycle` 로 거절된다."""
    t = _tag()
    task = f"CY-{t}"
    uid, sid = await _owner(db)
    try:
        r1 = await _rep(db, uid, sid, project="", code="")
        r2 = await _rep(db, uid, sid, project="", code="")
        async with SessionLocal() as a, SessionLocal() as b:
            got_a = await onto.set_revision(a, await a.get(ImpactReport, r1), task_key=task, code="dv1",
                                            supersedes=f"{task}@pv1", decided_by="a@x")
            assert got_a["ok"], got_a
            job = asyncio.create_task(onto.set_revision(b, await b.get(ImpactReport, r2), task_key=task, code="pv1",
                                                        supersedes=f"{task}@dv1", decided_by="b@x"))
            waited = await _waits_on(a, job)
            await a.commit()
            got_b = await asyncio.wait_for(job, 60)
            await b.commit()
        assert waited, "뒤의 확정이 앞 확정을 기다리지 않았다"
        assert got_b["ok"] is False and got_b["error"] == "cycle", got_b
    finally:
        await _drop(uid, sid, [task])


async def test_a_confirm_waiting_on_the_previous_line_lock_holds_no_revision_name(db):
    """앞 판 줄 잠금은 판 이름보다 **먼저** 쥔다 — 받기의 이름 바뀜 반영은 그 잠금을 쥔 채 과제마다 판 이름을 나눠 쥐는데, 이름을 쥔 확정이
    그 잠금을 기다리면 둘이 서로를 기다렸다(교착). 반영이 줄 잠금 · 판 이름 하나를 쥔 동안 앞 판을 적는 확정은 판 이름을 쥐지 않고 줄
    잠금 앞에서 기다리므로, 반영이 그 확정의 판 이름을 이어서 쥘 수 있다."""
    t = _tag()
    task = f"LO-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project="", code="")
        async with SessionLocal() as reflect, SessionLocal() as hand:
            await onto.lock_supersedes(reflect)                                  # 반영이 앞 과제를 옮기며 쥔 것
            await onto.lock_revision_names(reflect, [f"{task}@pre"])
            job = asyncio.create_task(onto.set_revision(hand, await hand.get(ImpactReport, rid), task_key=task, code="dv1",
                                                        supersedes=f"{task}@pre", decided_by="h@x"))
            assert await _waits_on(reflect, job), "확정이 줄 잠금을 기다리지 않았다"
            await asyncio.wait_for(onto.lock_revision_names(reflect, [f"{task}@dv1"]), 10)   # 다음 과제의 이름 — 교착이면 깨진다
            await reflect.commit()
            got = await asyncio.wait_for(job, 60)
            await hand.commit()
        assert got["ok"], got
    finally:
        await _drop(uid, sid, [task])


async def test_the_model_rename_leg_does_not_write_back_a_stale_copy_over_a_hand_confirm(db, monkeypatch):
    """받기 반영의 모델 이름 바뀜(`properties.model` 고치기)은 판 이름을 쥐고 **새로 읽은 뒤** 고친다 — 예전엔 이름 잠금 없이 우리 판을
    통째로 읽어 두고 고쳐, 그새 같은 판을 확정한 사람의 칸(메모 · 확정한 사람)을 옛 사본으로 덮었다(재검토 11-14 P-04). 확정이 굳을 때까지
    기다렸다가 그 위에 모델만 바꾼다."""
    t = _tag()
    task, old_m, new_m = f"PM-{t}", f"MOD-old-{t}", f"MOD-new-{t}"
    uid, sid = await _owner(db)
    try:
        rid = await _rep(db, uid, sid, project="", code="")
        async with SessionLocal() as s0:
            assert (await onto.set_revision(s0, await s0.get(ImpactReport, rid), task_key=task, code="dv1", model_key=old_m))["ok"]
            await s0.commit()
        real = onto.renamed_keys

        async def models_renamed(sdb, type_slug):
            return {old_m: new_m} if type_slug == onto.TYPE_MODEL else await real(sdb, type_slug)
        monkeypatch.setattr(onto, "renamed_keys", models_renamed)
        async with SessionLocal() as hand, SessionLocal() as sync:
            got = await onto.set_revision(hand, await hand.get(ImpactReport, rid), task_key=task, code="dv1",
                                          decided_by="h@x", note="사람이 다시 봤다")
            assert got["ok"], got
            job = asyncio.create_task(onto.reflect_after_sync(sync))
            waited = await _waits_on(hand, job)
            await hand.commit()
            out = await asyncio.wait_for(job, 60)
            await sync.commit()
        assert waited, "모델 반영이 확정을 기다리지 않았다"
        assert out["models"] >= 1, out
        async with SessionLocal() as f:
            props = (await f.execute(select(OntoObject.properties).where(
                OntoObject.type_slug == onto.TYPE_REVISION, OntoObject.key == f"{task}@dv1"))).scalar_one()
        assert (props.get("model"), props.get("note"), props.get("decided_by")) == (new_m, "사람이 다시 봤다", "h@x"), props
    finally:
        await _drop(uid, sid, [task])


async def test_the_merged_move_press_does_not_wait_on_a_held_alias_row(db):
    """합친 과제 옮기기 누름은 기다리지 않는다(F-08) — 그 과제를 가리키는 별칭 행을 다른 트랜잭션이 고치는 중이어도 마지막 별칭 고침에서
    기다리지 않고 바로 409 `busy` 다. 예전엔 리포트 · 판 이름은 NOWAIT 로 봤지만 별칭 행은 보지 않아 그 트랜잭션이 끝날 때까지 답이 없었다
    (다음 판 목록 11-15)."""
    t = _tag()
    a, b, word = f"MA-{t}", f"MB-{t}", f"별칭W-{t}"
    uid, sid = await _owner(db)
    try:
        await _task(db, a)
        await _task(db, b)
        rid = await _rep(db, uid, sid, project=a, code="dv1")
        async with SessionLocal() as s0:
            assert (await onto.link_from_eng_meta(s0, await s0.get(ImpactReport, rid)))["ok"]
            assert (await onto.confirm_alias(s0, alias=word, key=a, by="k@x"))["ok"]
            await s0.commit()
        await sp_core.save_rows(db, onto.TYPE_TASK, [{"key": a, "deleted": True, "merged_into": b, "status": "active",
                                                      "updated_at": "T2"}])
        await db.commit()
        async with SessionLocal() as holder, SessionLocal() as admin:
            assert (await onto.confirm_alias(holder, alias=word, key=a, by="h@x", note="고치는 중"))["ok"]   # 커밋 전
            got = await asyncio.wait_for(onto.move_merged_task(admin, a, by="admin@x"), 10)
            await admin.rollback()
            await holder.rollback()
        assert not got["ok"] and got["error"] == "busy", got
    finally:
        await _drop(uid, sid, [a, b])
