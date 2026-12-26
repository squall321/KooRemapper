# 자동 파이프라인 전각도 낙하 KR-AP2 — 확인(읽기만) · 제출(idem) · 사슬 나아가기 · 상태 다섯 낱말 · 결과 봉투(단위 · unknown) · 취소
"""포털 계약 v1.1 §2 · §4(1 · 2 · 4 · 5) · 계획 docs/01-plan/features/auto-pipeline-1127.plan.md · 사용자 결정 11-27.

stcx · 후처리 예약은 돌리지 않는다 — 잡 행의 상태 · 외부 표지를 시험이 바꿔 워커가 한 일을 흉내 낸다(사슬의 이음만 잰다).
공유 시험 DB 라 이 시험이 만든 행만 치운다. 잡은 status 를 queued 로 넣지 않는다 — 떠 있는 dev 워커가 집을 수 있다(시험 환경
함정) — 그래서 만든 즉시 시험이 running 으로 바꾼다.
"""
from __future__ import annotations

import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from sqlalchemy import delete, func, select, update

from app.config import settings
from app.database import SessionLocal
from app.models import AutoRun, ImpactReport, Job, Session, SessionFile, User
from app.modules.auto import drop
from app.modules.auto.services import AutoError
from app.shared import security, storage

pytestmark = pytest.mark.asyncio(loop_scope="session")
DECK = b"*KEYWORD\n*PART\npart\n1,1,1\n*END\n"


async def _user(db) -> User:
    u = User(email=f"ad_{uuid.uuid4().hex}@kooremapper.test", password_hash=security.hash_password("x"), is_active=True)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _source(db, u, *, files=(("main.k", DECK),), task="과제-A", rev="dv1") -> Session:
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name="src", storage_path=storage.session_rel_dir(u.id, sid), task_key=task, dev_rev=rev)
    db.add(s)
    await db.flush()
    for name, body in files:
        rel = f"{s.storage_path}/{name}"
        storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
        storage.abs_path(rel).write_bytes(body)
        db.add(SessionFile(session_id=sid, filename=name, rel_path=rel, kind="input", size_bytes=len(body), sha256=None))
    await db.commit()
    return s


def _subject(s):
    return {"project": s.task_key, "revision": s.dev_rev, "refs": {"dynaforge": s.id}}


@pytest.fixture()
def ready(monkeypatch):
    """제출할 수 있는 박스 — stcx 설정 · 공유 폴더 스위치 · 제출 계정(만든 뒤 email 을 넣는다)."""
    for k, v in (("gateway_pat", "kr_x"), ("stcx_backend_url", "http://stcx.test"), ("stcx_work_root", "/w"),
                 ("stcx_lstc_ip", "10.0.0.1"), ("auto_drop_infra_ready", True)):
        monkeypatch.setattr(settings, k, v)

    def set_submitter(u):
        monkeypatch.setattr(settings, "auto_submit_email", u.email)
    return set_submitter


async def _cleanup(users):
    ids = [u if isinstance(u, int) else u.id for u in users]
    async with SessionLocal() as db:
        runs = (await db.execute(select(AutoRun).where(AutoRun.created_by.in_(ids)))).scalars().all()
        rids = [r.report_id for r in runs if r.report_id]
        await db.execute(delete(AutoRun).where(AutoRun.created_by.in_(ids)))
        if rids:
            await db.execute(delete(ImpactReport).where(ImpactReport.id.in_(rids)))
        sids = (await db.execute(select(Session.id).where(Session.user_id.in_(ids)))).scalars().all()
        await db.execute(delete(Job).where(Job.session_id.in_(sids)))
        await db.execute(delete(ImpactReport).where(ImpactReport.session_id.in_(sids)))
        await db.execute(delete(SessionFile).where(SessionFile.session_id.in_(sids)))
        await db.execute(delete(Session).where(Session.id.in_(sids)))
        await db.execute(delete(User).where(User.id.in_(ids)))
        await db.commit()
    for uid in ids:
        shutil.rmtree(storage.abs_path(storage.session_rel_dir(uid, "x")).parent, ignore_errors=True)


async def _counts(db):
    return tuple([(await db.execute(select(func.count()).select_from(t))).scalar_one() for t in (AutoRun, Job, Session)])


# ── profile · 확인 ─────────────────────────────────────────────────────────

async def test_profiles_say_two_profiles_and_whether_a_submit_identity_exists(db, monkeypatch):
    u = await _user(db)
    try:
        monkeypatch.setattr(settings, "auto_submit_email", "")
        got = await drop.profiles(db)
        assert [p["id"] for p in got["profiles"]] == ["fullangle_162", "fullangle_26"] and got["service_identity"] is False
        assert got["profiles"][0]["cost"]["cores"] == 324 and "campaign_id" in got["profiles"][0]["criteria_source"]
        monkeypatch.setattr(settings, "auto_submit_email", u.email)
        assert (await drop.profiles(db))["service_identity"] is True
    finally:
        await _cleanup([u])


async def test_check_names_every_missing_thing_and_changes_nothing(db, monkeypatch):
    u = await _user(db)
    uid = u.id
    try:
        monkeypatch.setattr(settings, "auto_submit_email", "")
        monkeypatch.setattr(settings, "auto_drop_infra_ready", False)
        s = await _source(db, u, task=None, rev=None, files=(("a.k", DECK), ("b.k", DECK)))
        sid = s.id
        before = await _counts(db)
        got = await drop.check(db, u, _subject(s), "fullangle_162")
        await db.rollback()                         # 확인이 남긴 것이 있으면 여기서 버려진다 — 아래는 새 세션으로 본다
        kinds = [m["kind"] for m in got["missing"]]
        assert got["ready"] is False
        assert {"project_key", "revision", "input", "infra", "permission"} <= set(kinds), kinds
        assert any("SH-01" in m["why"] for m in got["missing"] if m["kind"] == "infra"), "공유 폴더 전을 infra 로 말하지 않았다"
        assert await _counts(db) == before, "확인이 무언가를 만들었다(계약 §4-2)"
        async with SessionLocal() as f:
            assert not (await f.execute(select(SessionFile.sha256).where(SessionFile.session_id == sid))).scalars().first(), \
                "확인이 sha 를 남겼다 — 아무것도 바꾸지 않는다"
    finally:
        await _cleanup([uid])


async def test_a_deck_with_an_include_is_not_ready(db, ready):
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u, files=(("main.k", b"*KEYWORD\n*INCLUDE\nparts.k\n*END\n"),))
        got = await drop.check(db, u, _subject(s), "fullangle_26")
        assert [m.get("name") for m in got["missing"]] == ["deck_include"], got["missing"]
    finally:
        await _cleanup([u])


async def test_check_is_ready_with_the_deck_sha_when_everything_is_set(db, ready):
    import hashlib
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got = await drop.check(db, u, _subject(s), "fullangle_162")
        assert got["ready"] is True and got["missing"] == []
        assert got["inputs"] == [{"kind": "deck", "ref": got["inputs"][0]["ref"], "name": "main.k",
                                  "sha256": hashlib.sha256(DECK).hexdigest(), "at": got["inputs"][0]["at"]}]
        async with SessionLocal() as f:                # 답에는 재서 싣되 남기지 않는다(계약 §4-2)
            assert (await f.execute(select(SessionFile.sha256).where(SessionFile.session_id == s.id))).scalar_one() is None, \
                "확인이 sha 를 DB 에 남겼다"
        with pytest.raises(AutoError) as e:
            await drop.check(db, u, _subject(s), "nope")
        assert e.value.error == "bad_profile"
    finally:
        await _cleanup([u])


# ── 제출 · 사슬 ───────────────────────────────────────────────────────────

async def _submit(db, u, s, key="ab" * 32):
    got = await drop.submit(db, u, _subject(s), "fullangle_162", key)
    run = await db.get(AutoRun, got["run_ref"])
    await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(status="running"))   # 떠 있는 워커가 집지 않게
    await db.commit()
    await db.refresh(run)
    return got, run


async def test_the_same_idem_key_submits_once(db, ready):
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        key = uuid.uuid4().hex * 2
        first, run = await _submit(db, u, s, key)
        again = await drop.submit(db, u, _subject(s), "fullangle_162", key)
        assert first["created"] is True and again == {"run_ref": first["run_ref"], "state": "running", "created": False}
        assert (await db.execute(select(func.count()).select_from(AutoRun).where(AutoRun.idem_key == key))).scalar_one() == 1
        job = await db.get(Job, run.stcx_job_id)
        assert job.operation == "stcx_fullangle_drop" and job.args["num_directions"] == 162 and job.user_id == u.id
        assert job.session_id != s.id, "원천 세션에서 돌렸다 — 실행 세션(제출 계정 소유)에 복사해야 한다"
        copied = (await db.execute(select(SessionFile).where(SessionFile.session_id == job.session_id))).scalar_one()
        assert copied.filename == "main.k" and storage.abs_path(copied.rel_path).read_bytes() == DECK
    finally:
        await _cleanup([u])


async def test_submit_refuses_when_not_ready_and_creates_nothing(db, monkeypatch):
    u = await _user(db)
    uid = u.id
    try:
        monkeypatch.setattr(settings, "auto_drop_infra_ready", False)
        s = await _source(db, u)
        subject = _subject(s)
        before = await _counts(db)
        with pytest.raises(AutoError) as e:
            await drop.submit(db, u, subject, "fullangle_162", "cd" * 32)
        assert e.value.error == "not_ready" and any(m["kind"] == "infra" for m in e.value.extra["missing"])
        await db.rollback()
        assert await _counts(db) == before
        with pytest.raises(AutoError) as e:
            await drop.submit(db, await db.get(User, uid), subject, "fullangle_162", "NOT-HEX")
        assert e.value.error == "bad_idem_key"
    finally:
        await _cleanup([uid])


async def test_auto_submit_is_outside_the_stcx_plat_gate(db, ready, monkeypatch):
    """자동 파이프라인은 stcx 권한 관문(plat:smarttwin) 밖이다(사용자 결정 12-03 「자동 파이프라인은 빼고 문서로」) — 스위치를 켜고 plat 머리
    없이 불러도 auto_submit 은 제출 계정 명의의 stcx 잡을 queued 로 낸다. 같은 사람이 잡 만들기 라우트로 같은 op 을 내면 막힌다(스위치가
    정말 켜져 있다는 대조)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from group_helpers import auth, client
    monkeypatch.setattr(settings, "stcx_require_plat", True)
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        async with client() as c:
            r = await c.post("/api/v1/auto/submit", headers=auth(u),
                             json={"subject": _subject(s), "profile": "fullangle_26", "idem_key": uuid.uuid4().hex * 2})
            assert r.status_code == 200 and r.json()["data"]["created"] is True, r.text
            run = await db.get(AutoRun, r.json()["data"]["run_ref"])
            job = await db.get(Job, run.stcx_job_id)
            got = (job.operation, job.status, job.error_summary)
            await db.execute(update(Job).where(Job.id == job.id).values(status="running"))   # 떠 있는 워커가 집지 않게
            await db.commit()
            assert got == ("stcx_fullangle_drop", "queued", None), got
            r = await c.post(f"/api/v1/sessions/{s.id}/jobs", headers=auth(u),
                             json={"operation": "stcx_fullangle_drop", "args": {"model": "main.k", "num_directions": 26}})
            assert r.status_code == 403 and r.json()["data"]["error"] == "plat_required", r.text
    finally:
        await _cleanup([u])


async def test_the_chain_runs_to_a_result_with_units_and_an_unknown_verdict(db, ready):
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        assert (await drop.status(db, u, got["run_ref"]))["state"] == "running"
        with pytest.raises(AutoError) as e:
            await drop.result(db, u, got["run_ref"])
        assert e.value.error == "not_done"
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(external_ref={"slurm_job_id": "4242"}))
        await db.commit()
        st = await drop.status(db, u, got["run_ref"])
        await db.refresh(run)
        pp = await db.get(Job, run.postprocess_job_id)
        assert st["state"] == "running" and "4242" in st["detail"] and run.stage == "postprocess"
        assert (pp.operation, pp.args["job_key"], pp.args["project"], pp.args["dev_rev"]) == \
            ("postprocess", "stcx:4242", "과제-A", "dv1"), pp.args
        rid = uuid.uuid4().hex[:26].upper()
        db.add(ImpactReport(id=rid, session_id=pp.session_id, user_id=u.id, kind="sphere", n_cases=162, max_severity="WARNING",
                            summary={"worst_stress": {"value": 812.5}, "worst_g": {"value": 4321.0}, "successful_runs": 160,
                                     "failed_runs": 2, "unit_system": {"id": "ton-mm-s", "detected": True, "g_factor": 9806.65}},
                            reservation={"manifest": {"result_dir": "/data/single/x/drop_4242"}}))
        await db.execute(update(Job).where(Job.id == pp.id).values(status="succeeded", external_ref={"report_ids": [rid]}))
        await db.commit()
        assert (await drop.status(db, u, got["run_ref"]))["state"] == "done"
        env = await drop.result(db, u, got["run_ref"])
        assert env["verdict"] == "unknown" and env["subject"] == _subject(s) and env["report_id"] == rid
        m = {x["name"]: x for x in env["metrics"]}
        assert (m["peak_stress"]["value"], m["peak_stress"]["unit"]) == (812.5, "MPa")
        assert (m["peak_acceleration"]["unit"], m["failed_runs"]["value"]) == ("G", 2.0)
        assert all(x["unit"] and x["verdict"] == "unknown" and x["limit"] is None for x in env["metrics"]), "계약 §4-4"
        assert env["artifacts"] == [{"kind": "result_dir", "location": "/data/single/x/drop_4242"}]
        assert any("기준" in n for n in env["notes"]) and "error" not in env
    finally:
        await _cleanup([u])


@pytest.mark.parametrize("us,want", [(None, set()), ({"id": "ton-mm-s", "detected": False, "note": "밀도 없음"}, set()),
                                     ({"id": "ton-mm-ms", "detected": True}, {"peak_acceleration"}),
                                     ({"id": "SI", "detected": True}, {"peak_stress", "peak_acceleration"}),
                                     ({"id": "kg-mm-ms", "detected": True}, {"peak_stress", "peak_acceleration"})])
async def test_metrics_carry_a_unit_or_are_left_out_with_a_note(us, want):
    r = ImpactReport(id="R", session_id="S", user_id=1, kind="sphere", n_cases=1,
                     summary={"worst_stress": {"value": 5.0e8}, "worst_g": {"value": 10.0}, "unit_system": us})
    metrics, notes = drop._metrics(r)
    assert {x["name"] for x in metrics} - {"successful_runs", "failed_runs"} == want, (us, metrics)
    mpa = {"SI": 500.0, "kg-mm-ms": 5.0e11}.get(us["id"]) if us else None      # Pa · GPa 를 MPa 로
    if mpa:
        got = next(x for x in metrics if x["name"] == "peak_stress")
        assert (got["value"], got["unit"]) == (mpa, "MPa"), "응력을 MPa 로 바꾸지 않았다"
    if want != {"peak_stress", "peak_acceleration"}:
        assert any("싣지 않았습니다" in n for n in notes), notes


async def test_a_failed_or_cancelled_job_ends_the_run_with_its_reason(db, ready):
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(status="failed", error_summary="덱 반입 실패"))
        await db.commit()
        st = await drop.status(db, u, got["run_ref"])
        assert st["state"] == "failed" and "덱 반입 실패" in st["detail"]
        got2, run2 = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(Job).where(Job.id == run2.stcx_job_id).values(status="canceled"))
        await db.commit()
        assert (await drop.status(db, u, got2["run_ref"]))["state"] == "cancelled", "canceled → cancelled 로 바꾸지 않았다"
    finally:
        await _cleanup([u])


async def test_cancel_only_before_it_reaches_the_cluster_and_others_cannot_see_the_run(db, ready, monkeypatch):
    u, other = await _user(db), await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got = await drop.submit(db, u, _subject(s), "fullangle_26", uuid.uuid4().hex * 2)
        assert (await drop.cancel(db, u, got["run_ref"]))["state"] == "cancelled"
        job = await db.get(Job, (await db.get(AutoRun, got["run_ref"])).stcx_job_id)
        assert job.status == "canceled"
        got2, run2 = await _submit(db, u, s, uuid.uuid4().hex * 2)
        with pytest.raises(AutoError) as e:
            await drop.cancel(db, u, got2["run_ref"])
        assert e.value.error == "not_cancellable"
        with pytest.raises(AutoError) as e:
            await drop.status(db, other, got2["run_ref"])
        assert e.value.error == "not_found", "남의 실행이 보였다"
        monkeypatch.setattr(type(settings), "auto_service_email_set", property(lambda self: frozenset({other.email.lower()})))
        assert (await drop.status(db, other, got2["run_ref"]))["state"] == "running", "서비스 계정이 실행을 못 봤다"
    finally:
        await _cleanup([u, other])


async def test_a_run_cancelled_before_the_cluster_stamps_its_stcx_job_so_job_finished_comes(db, ready, monkeypatch):
    """내기 전에 취소한 실행의 stcx 잡은 끝난 시각을 취소 트랜잭션 안의 DB 시각으로 단다 — 없으면 그 잡의 job.finished 가 바뀐 것 목록에
    영영 안 났다(검토 2차). 울타리는 걷는다(test_changes_fence 가 잰다)."""
    from app.modules.changes import services as changes_svc

    async def open_ended(_db):
        return datetime.max.replace(tzinfo=timezone.utc), ""
    monkeypatch.setattr(changes_svc, "_horizon", open_ended)
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got = await drop.submit(db, u, _subject(s), "fullangle_26", uuid.uuid4().hex * 2)
        assert (await drop.cancel(db, u, got["run_ref"]))["state"] == "cancelled"
        job = await db.get(Job, (await db.get(AutoRun, got["run_ref"])).stcx_job_id)
        await db.refresh(job)
        assert job.status == "canceled" and job.finished_at is not None and job.finished_at >= job.created_at, job.finished_at
        feed = await changes_svc.changes(db, u, affiliation="", cursor=None, since=job.created_at,
                                         kinds=[changes_svc.JOB_FINISHED], limit=500)
        seen = [e for e in feed["events"] if e["id"] == job.id]
        assert seen and seen[0]["status"] == "canceled" and seen[0]["at"] == job.finished_at, seen
    finally:
        await _cleanup([u])


async def test_cancel_loses_to_a_worker_that_picked_the_job_between_read_and_update(db, ready, monkeypatch):
    """취소가 잡을 queued 로 읽은 뒤 · 고치기 전에 워커가 그 잡을 집으면(running) 취소는 not_cancellable 이다 — 예전에는 낡은 status 를 보고
    WHERE 없이 고쳐 running 을 canceled 로 덮고 실행을 닫았다(stcx 에 내는 중인 잡 · 검토 3차). 잡 · 실행은 그대로 둔다."""
    u = await _user(db)
    uid = u.id                                   # 진 취소는 되감는다 — 읽은 객체가 만료된다
    try:
        ready(u)
        s = await _source(db, u)
        got = await drop.submit(db, u, _subject(s), "fullangle_26", uuid.uuid4().hex * 2)
        run = await db.get(AutoRun, got["run_ref"])
        jid = run.stcx_job_id
        real_jobs, calls = drop._jobs, []

        async def worker_picks_after_read(dbx, r):
            out = await real_jobs(dbx, r)
            calls.append(out[0].status if out[0] is not None else None)
            if len(calls) == 2:                  # 취소 자신의 읽기(첫째는 advance) — 읽은 뒤 워커가 집는다
                async with SessionLocal() as worker:
                    await worker.execute(update(Job).where(Job.id == jid).values(status="running"))
                    await worker.commit()
            return out
        monkeypatch.setattr(drop, "_jobs", worker_picks_after_read)
        with pytest.raises(AutoError) as e:
            await drop.cancel(db, u, got["run_ref"])
        assert e.value.error == "not_cancellable" and "이미 stcx 에 냈습니다" in e.value.detail, (e.value.error, e.value.detail)
        assert calls == ["queued", "queued"], calls
        async with SessionLocal() as v:
            job, left = await v.get(Job, jid), await v.get(AutoRun, got["run_ref"])
            assert (job.status, job.finished_at, left.stage, left.finished_at) == ("running", None, "stcx", None), \
                (job.status, left.stage)
    finally:
        await _cleanup([uid])


async def test_a_finished_stcx_job_without_a_slurm_number_fails_plainly(db, ready):
    """제출 응답을 잃고 work_dir 로 되찾은 잡은 Slurm 번호가 없을 수 있다 — 후처리 예약을 걸 키가 없으니 까닭과 함께 실패다."""
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(status="succeeded",
                                                                             external_ref={"registry_id": 9}))
        await db.commit()
        st = await drop.status(db, u, got["run_ref"])
        assert st["state"] == "failed" and "Slurm 잡 번호가 없습니다" in st["detail"], st
    finally:
        await _cleanup([u])


@pytest.mark.parametrize("info", [{"revision": None}, {}, None, "raise"])
async def test_app_version_is_never_empty_even_without_a_binary_revision(info, monkeypatch):
    """바이너리 판을 모르는 박스에서도 app_version 은 빈 글이 아니다(계약 §2 · §4-4 — 포털이 봉투를 버린다, 13c3ac3e)."""
    import app.shared.buildinfo as bi

    def fake(_path):
        if info == "raise":
            raise OSError("BUILD_INFO 를 못 읽음")
        return info
    monkeypatch.setattr(bi, "build_info", fake)
    assert drop.app_version() == "unknown"
    monkeypatch.setattr(bi, "build_info", lambda _p: {"revision": "6a90a4166a4e34613d71f6ab11bfc2831fd23973"})
    assert drop.app_version() == "6a90a416"



# ── 워커의 쓸기 — 아무도 auto_status 를 묻지 않아도 실행이 끝난다(바뀐 것 목록 auto_run.finished) ──────────────────────────

async def test_the_worker_sweep_finishes_a_run_and_emits_its_event_without_anyone_asking(db, ready, monkeypatch):
    """stcx 잡이 Slurm 번호를 얻으면 쓸기가 후처리를 예약하고, 예약이 리포트를 들이면 done 으로 닫는다 — auto_status · auto_result 를
    부르지 않는다. 끝난 시각은 닫는 트랜잭션 안의 DB 시각이고 만든 사람의 바뀐 것 목록에 auto_run.finished 가 난다.
    울타리는 걷는다 — 공유 시험 DB 의 남의 열린 트랜잭션이 울타리를 쥘 수 있고, 울타리는 test_changes_fence 가 잰다."""
    from app.modules.changes import services as changes_svc

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from group_helpers import auth, client

    async def nobody(*_a, **_k):
        raise AssertionError("이 시험은 auto_status · auto_result 를 부르지 않는다")

    async def open_ended(_db):
        return datetime.max.replace(tzinfo=timezone.utc), ""
    monkeypatch.setattr(drop, "status", nobody)
    monkeypatch.setattr(drop, "result", nobody)
    monkeypatch.setattr(changes_svc, "_horizon", open_ended)
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(external_ref={"slurm_job_id": "4343"}))
        await db.commit()
        assert await drop.advance_due() >= 1
        await db.refresh(run)
        assert run.stage == "postprocess" and run.postprocess_job_id, run.stage
        rid = uuid.uuid4().hex[:26].upper()
        db.add(ImpactReport(id=rid, session_id=run.run_session_id, user_id=u.id, kind="sphere"))
        await db.execute(update(Job).where(Job.id == run.postprocess_job_id)
                         .values(status="succeeded", finished_at=func.clock_timestamp(), external_ref={"report_ids": [rid]}))
        await db.commit()
        assert await drop.advance_due() >= 1
        await db.refresh(run)
        assert (run.stage, run.report_id) == ("done", rid) and run.finished_at is not None
        async with client() as c:
            r = await c.get("/api/v1/changes", params={"kinds": "dynaforge.auto_run.finished", "limit": 500,
                                                       "since": run.created_at.isoformat()}, headers=auth(u))
        assert r.status_code == 200, r.text
        seen = [e for e in r.json()["data"]["events"] if e["id"] == run.run_ref]
        assert seen and seen[0]["state"] == "done" and seen[0]["report_id"] == rid, seen
        assert datetime.fromisoformat(seen[0]["at"]) == run.finished_at
    finally:
        await _cleanup([u])


async def test_two_advances_at_once_reserve_one_postprocess(db, ready):
    """쓸기와 auto_status 가 같은 실행을 함께 밀어도 후처리 예약은 하나다 — 실행 행을 잠그고 새로 읽는다."""
    import asyncio
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(external_ref={"slurm_job_id": "4444"}))
        await db.commit()

        async def push():
            async with SessionLocal() as x:
                await drop.advance(x, await x.get(AutoRun, got["run_ref"]))
        await asyncio.gather(push(), push(), push())
        n = (await db.execute(select(func.count()).select_from(Job).where(
            Job.session_id == run.run_session_id, Job.operation == drop.POSTPROCESS_OP))).scalar_one()
        assert n == 1, f"후처리 예약이 {n}개 생겼다"
    finally:
        await _cleanup([u])


async def test_advancing_while_the_run_session_is_deleted_does_not_deadlock(db, ready, monkeypatch):
    """사슬을 밀며 후처리 예약을 넣는 동안(advance) 실행 세션을 지워도 교착이 없다 — 지우기는 세션 행을 잠근 뒤 SET NULL 로 실행 행에 오고,
    예약 잡을 넣으면 FK 가 세션 행에 KEY SHARE 를 건다. advance 가 실행 행부터 잠그면 둘이 서로를 기다렸다(검토 2차). 두 세션의 차례를
    맞춰 잰다 — advance 가 잠근 채 멈춘 사이 지우기를 걸고, 지우기가 잠금을 기다리는 것을 본 뒤 advance 를 놓는다."""
    import asyncio

    from sqlalchemy import text
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(external_ref={"slurm_job_id": "4545"}))
        await db.commit()
        rsid = run.run_session_id
        held, waiting = asyncio.Event(), asyncio.Event()
        real_jobs = drop._jobs

        async def gated(dbx, r):
            out = await real_jobs(dbx, r)
            held.set()                          # advance 가 잠금을 쥔 채 — 예약 잡을 넣기 전
            await asyncio.wait_for(waiting.wait(), 20)
            return out
        monkeypatch.setattr(drop, "_jobs", gated)

        async def push():
            async with SessionLocal() as x:
                await drop.advance(x, await x.get(AutoRun, got["run_ref"]))

        async def erase():
            await asyncio.wait_for(held.wait(), 20)
            async with SessionLocal() as y:
                pid = (await y.execute(text("SELECT pg_backend_pid()"))).scalar_one()

                async def watch():
                    for _ in range(200):
                        async with SessionLocal() as z:
                            w = (await z.execute(text("SELECT wait_event_type FROM pg_stat_activity WHERE pid = :p"),
                                                 {"p": pid})).scalar()
                        if w == "Lock":
                            break
                        await asyncio.sleep(0.05)
                    waiting.set()
                watcher = asyncio.create_task(watch())
                await y.execute(delete(Session).where(Session.id == rsid))
                await y.commit()
                await watcher

        res = await asyncio.wait_for(asyncio.gather(push(), erase(), return_exceptions=True), 60)
        assert not [r for r in res if isinstance(r, BaseException)], f"교착(또는 다른 실패): {res}"
        async with SessionLocal() as v:
            left = await v.get(AutoRun, got["run_ref"])
            assert left.run_session_id is None and await v.get(Session, rsid) is None
    finally:
        await _cleanup([u])


async def test_advance_locks_the_run_session_for_key_share_and_a_session_edit_is_not_blocked(db, ready, monkeypatch):
    """advance 는 실행 세션 행을 FOR KEY SHARE 로 잠근다(독스트링 그대로) — with_for_update(key_share=True) 만 주면 SQLAlchemy 는 FOR NO KEY
    UPDATE 를 내 세션 고치기(이름 · 공개 범위 — 열쇠가 아닌 칸)와 부딪혔다(검토 3차). 실제로 나간 SQL 에서 잠금 글을 못 박고, 잠근 채 다른
    접속이 그 세션 이름을 고쳐도 기다리지 않는 것을 본다. 실행 행은 FOR UPDATE."""
    import asyncio
    import re

    from sqlalchemy import event, text

    from app.database import engine
    u = await _user(db)
    sent: list[str] = []

    def grab(_conn, _cursor, statement, *_a):
        if re.search(r"\bFOR (NO KEY UPDATE|KEY SHARE|UPDATE|SHARE)\b", statement):
            sent.append(statement)
    try:
        ready(u)
        s = await _source(db, u)
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        rsid = run.run_session_id
        held, edited = asyncio.Event(), asyncio.Event()
        real_jobs = drop._jobs

        async def gated(dbx, r):
            held.set()                          # 두 잠금을 쥔 채
            await asyncio.wait_for(edited.wait(), 20)
            return await real_jobs(dbx, r)
        monkeypatch.setattr(drop, "_jobs", gated)

        async def push():
            async with SessionLocal() as x:
                await drop.advance(x, await x.get(AutoRun, got["run_ref"]))

        async def edit():
            await asyncio.wait_for(held.wait(), 20)
            try:
                async with SessionLocal() as y:
                    await y.execute(text("SET LOCAL lock_timeout = '3s'"))
                    await y.execute(update(Session).where(Session.id == rsid).values(name="고친 이름"))
                    await y.commit()
            finally:
                edited.set()
        event.listen(engine.sync_engine, "before_cursor_execute", grab)
        try:
            res = await asyncio.wait_for(asyncio.gather(push(), edit(), return_exceptions=True), 60)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", grab)
        assert not [r for r in res if isinstance(r, BaseException)], f"세션 고치기가 advance 의 잠금에 막혔다: {res}"
        locks = [re.search(r"\bFOR (NO KEY UPDATE|KEY SHARE|UPDATE|SHARE)\b", q).group(0) for q in sent]
        assert locks[:2] == ["FOR KEY SHARE", "FOR UPDATE"] and "sessions" in sent[0] and "auto_runs" in sent[1], sent
    finally:
        await _cleanup([u])


async def test_a_run_that_keeps_breaking_the_sweep_is_failed_with_its_reason_and_then_skipped(db, ready, monkeypatch):
    """advance 가 실행 하나에서 계속 깨지면(예상 밖 예외) 쓸기가 스캔마다 그 실행을 다시 골라 끝없이 되풀이했다 — 그런 실행 50개면 새 실행이
    밀리지 않는다(검토 2차). 잇달아 세 번 깨지면 까닭과 함께 failed 로 닫고(끝난 시각 — auto_run.finished), 다음 쓸기는 고르지 않는다. 다른
    실행은 그동안에도 민다. 밀리면 센 것을 지운다."""
    monkeypatch.setattr(drop, "_CRASHES", {})
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        bad, bad_run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        good, good_run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        for r in (bad_run, good_run):
            await db.execute(update(Job).where(Job.id == r.stcx_job_id).values(external_ref={"slurm_job_id": "4646"}))
        await db.commit()
        real, calls = drop.advance, []

        async def flaky(dbx, run):
            calls.append(run.run_ref)
            if run.run_ref == bad["run_ref"]:
                raise RuntimeError("사슬 결함")
            return await real(dbx, run)
        monkeypatch.setattr(drop, "advance", flaky)
        for _ in range(2):
            await drop.advance_due()
        await db.refresh(bad_run)
        await db.refresh(good_run)
        assert bad_run.stage == "stcx" and bad_run.finished_at is None, "잠깐의 탈일 수 있다 — 두 번으로는 닫지 않는다"
        assert good_run.stage == "postprocess", "깨진 실행 때문에 다른 실행이 밀리지 않았다"
        assert drop._CRASHES.get(bad["run_ref"]) == 2
        await drop.advance_due()
        await db.refresh(bad_run)
        assert bad_run.stage == "failed" and bad_run.finished_at is not None, (bad_run.stage, bad_run.detail)
        assert "3번 잇달아" in bad_run.detail and "RuntimeError: 사슬 결함" in bad_run.detail, bad_run.detail
        assert bad["run_ref"] not in drop._CRASHES
        st = drop.state_of(bad_run, (None, None))
        assert st["state"] == "failed" and "사슬 결함" in st["detail"], st
        calls.clear()
        await drop.advance_due()
        assert bad["run_ref"] not in calls, "닫은 실행을 다음 쓸기가 다시 골랐다"
    finally:
        await _cleanup([u])


async def test_a_run_that_ends_by_any_path_forgets_its_crash_count(db, ready, monkeypatch):
    """쓸기가 센 깨짐 수(_CRASHES)는 실행이 어느 길로 끝나든 지운다 — auto_status 가 닫은 실행 · 취소한 실행. 끝난 실행은 쓸기가 다시 고르지
    않아 예전에는 수가 프로세스 내내 남았다(검토 3차)."""
    monkeypatch.setattr(drop, "_CRASHES", {})
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        failed, failed_run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        cancelled = await drop.submit(db, u, _subject(s), "fullangle_26", uuid.uuid4().hex * 2)
        drop._CRASHES.update({failed["run_ref"]: 2, cancelled["run_ref"]: 1, "남의-실행": 1})
        await db.execute(update(Job).where(Job.id == failed_run.stcx_job_id).values(status="failed", error_summary="해석 실패"))
        await db.commit()
        assert (await drop.status(db, u, failed["run_ref"]))["state"] == "failed"
        assert (await drop.cancel(db, u, cancelled["run_ref"]))["state"] == "cancelled"
        assert drop._CRASHES == {"남의-실행": 1}, drop._CRASHES
    finally:
        await _cleanup([u])


async def test_the_worker_loop_runs_the_sweep(monkeypatch):
    """워커 고리가 스캔마다 쓸기를 부른다 — 고리를 한 바퀴 돌려 본다(다른 스캔 · 잡 집기는 빈 대역)."""
    import asyncio

    from app.worker import postprocess_return, runner_loop as rl

    class _NoDb:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *exc):
            return False

    async def _noop(*_a, **_k):
        return 0

    async def _none(_db):
        return None
    called = []

    async def sweep(*_a, **_k):
        called.append(1)
        rl._stop.set()
        return 0
    monkeypatch.setattr(rl, "SessionLocal", _NoDb)
    monkeypatch.setattr(rl, "_claim_one", _none)
    monkeypatch.setattr(rl, "reconcile_orphans", _noop)
    monkeypatch.setattr(rl, "_poll_external_once", _noop)
    monkeypatch.setattr(postprocess_return, "poll_due", _noop)
    monkeypatch.setattr(rl.plm_sync, "enabled", lambda: False)
    monkeypatch.setattr(drop, "advance_due", sweep)
    rl._stop.clear()
    try:
        await asyncio.wait_for(rl._loop(), 15)
    finally:
        rl._stop.clear()
    assert called, "워커 고리가 자동 실행 쓸기를 부르지 않았다"



# ── 캠페인 기준으로 판정(사용자 결정 12-03 D3) ───────────────────────────────

async def _campaign(db, u, criteria, groups=()):
    from app.models import Campaign
    from app.modules.campaigns import analysis as A
    cid = uuid.uuid4().hex[:26].upper()
    db.add(Campaign(id=cid, created_by=u.id, name=f"판정-{cid[:6]}"))
    await db.commit()
    if groups:
        await A.set_part_groups(db, cid, list(groups))
    await A.set_criteria(db, cid, [{"part_id": None, "group_key": None, "failure_mode": None, "source_platform": None,
                                    "source_record_id": None, "version": None, **c} for c in criteria])
    return cid


async def _finish(db, u, run, *, cases, unit_system=None):
    """사슬을 끝까지 민다 — Slurm 번호 → 예약 → 리포트(각도별 파트 값) 반입."""
    from app.models import ImpactCase
    await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(external_ref={"slurm_job_id": "77"}))
    await db.commit()
    await drop.status(db, u, run.run_ref)
    await db.refresh(run)
    pp = await db.get(Job, run.postprocess_job_id)
    rid = uuid.uuid4().hex[:26].upper()
    db.add(ImpactReport(id=rid, session_id=pp.session_id, user_id=u.id, kind="sphere", n_cases=len(cases),
                        summary={"unit_system": unit_system or {"id": "ton-mm-s", "detected": True}}))
    await db.flush()
    for i, pm in enumerate(cases):
        db.add(ImpactCase(report_id=rid, case_key=f"Run_{i}", parts_metrics=pm))
    await db.execute(update(Job).where(Job.id == pp.id).values(status="succeeded", external_ref={"report_ids": [rid]}))
    await db.commit()
    return await drop.result(db, u, run.run_ref)


async def _drop_campaigns(ids):
    from app.models import Campaign
    async with SessionLocal() as db:
        await db.execute(delete(Campaign).where(Campaign.id.in_(ids)))
        await db.commit()


async def test_a_campaign_judges_pass_and_fail_with_its_criteria(db, ready):
    """기준마다 각도 최댓값을 기준과 견준다 — 같거나 넘으면 fail, 하나라도 fail 이면 fail. 기준 출처는 limit_source · criteria_source."""
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        cases = [{"1": {"peak_stress": 300.0, "peak_plastic_strain": 0.01}, "2": {"peak_stress": 90.0}},
                 {"1": {"peak_stress": 812.5, "peak_plastic_strain": 0.02}, "2": {"peak_stress": 120.0}}]
        fail_c = await _campaign(db, u, [{"part_id": 1, "metric_axis": "von_mises", "criterion_value": 800.0, "unit": "MPa",
                                          "source_platform": "AIDH", "source_record_id": "R-1"},
                                         {"group_key": "all", "metric_axis": "effective_plastic_strain", "criterion_value": 0.05,
                                          "unit": ""}])
        pass_c = await _campaign(db, u, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 900.0, "unit": "MPa"}])
        cids += [fail_c, pass_c]
        got, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(AutoRun).where(AutoRun.run_ref == run.run_ref).values(campaign_id=fail_c))
        await db.commit()
        await db.refresh(run)
        env = await _finish(db, u, run, cases=cases)
        m = {x["name"]: x for x in env["metrics"]}
        assert env["verdict"] == "fail" and fail_c in env["criteria_source"], env
        assert (m["von_mises:part1"]["value"], m["von_mises:part1"]["limit"], m["von_mises:part1"]["verdict"]) == (812.5, 800.0, "fail")
        assert "AIDH R-1" in m["von_mises:part1"]["limit_source"]
        assert (m["effective_plastic_strain:all"]["value"], m["effective_plastic_strain:all"]["verdict"]) == (0.02, "pass")
        assert not any("기준이 정해지지 않았습니다" in n for n in env["notes"]), env["notes"]

        _, run2 = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(AutoRun).where(AutoRun.run_ref == run2.run_ref).values(campaign_id=pass_c))
        await db.commit()
        await db.refresh(run2)
        env2 = await _finish(db, u, run2, cases=cases)
        assert env2["verdict"] == "pass" and env2["metrics"][0]["value"] == 812.5, env2
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_all_is_every_part_even_when_the_campaign_has_groups(db, ready):
    """무리를 정한 캠페인의 기준 all 도 모든 파트로 잰다(사용자 결정 12-04 「all 은 모든 파트」) — 예전에는 모르는 무리로 unknown 이었다."""
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        cases = [{"1": {"peak_stress": 300.0}, "2": {"peak_stress": 90.0}}, {"1": {"peak_stress": 812.5}, "2": {"peak_stress": 120.0}}]
        cid = await _campaign(db, u, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 800.0, "unit": "MPa"}],
                              groups=[{"group_key": "back", "label": "뒤", "part_ids": [2], "part_key": None}])
        cids.append(cid)
        _, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(AutoRun).where(AutoRun.run_ref == run.run_ref).values(campaign_id=cid))
        await db.commit()
        await db.refresh(run)
        env = await _finish(db, u, run, cases=cases)
        m = {x["name"]: x for x in env["metrics"]}
        assert env["verdict"] == "fail", env                         # 모든 파트의 최댓값 812.5 ≥ 800 — 무리 back(120)이 아니다
        assert (m["von_mises:all"]["value"], m["von_mises:all"]["limit"]) == (812.5, 800.0)
        assert not any("캠페인에 없습니다" in n for n in env["notes"]), env["notes"]
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_unmeasurable_criteria_leave_the_verdict_unknown(db, ready):
    """잴 수 없는 기준이 남으면 unknown(fail 이 없을 때) — 단위계를 모르는 응력 축 · 값이 없는 파트 · 캠페인에 없는 무리. 지운 캠페인도."""
    from app.models import Campaign
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        cases = [{"1": {"peak_stress": 10.0, "peak_plastic_strain": 0.001}}]
        cid = await _campaign(db, u, [{"group_key": "all", "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""},
                                      {"part_id": 9, "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""},
                                      {"part_id": 1, "metric_axis": "von_mises", "criterion_value": 100.0, "unit": "MPa"}])
        cids.append(cid)
        _, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(AutoRun).where(AutoRun.run_ref == run.run_ref).values(campaign_id=cid))
        await db.commit()
        await db.refresh(run)
        env = await _finish(db, u, run, cases=cases, unit_system={"id": "ton-mm-ms", "detected": True})
        assert env["verdict"] == "unknown" and [x["verdict"] for x in env["metrics"] if x["limit"] is not None] == ["pass"], env
        assert any("MPa 를 정할 수 없어" in n for n in env["notes"]) and any("파트 9" in n for n in env["notes"])
        await db.execute(delete(Campaign).where(Campaign.id == cid))
        await db.commit()
        await db.refresh(run)
        env = await drop.result(db, u, run.run_ref)
        assert env["verdict"] == "unknown" and env["criteria_source"] is None and run.campaign_id is None
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_a_campaign_with_nothing_measured_says_so_instead_of_asking_for_a_campaign(db, ready):
    """캠페인을 주고 냈는데 잰 기준이 하나도 없으면(값이 없는 파트 · 기준값 없는 캠페인) notes 는 「판정 캠페인의 기준값을 재지 못했다」 다 —
    「판정 기준이 정해지지 않았다 … campaign_id 를 주면」 은 틀린 말이었다(검토 3차). 캠페인 없이 낸 실행은 예전 글 그대로."""
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        cases = [{"1": {"peak_stress": 10.0}}]
        absent = await _campaign(db, u, [{"part_id": 9, "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""}])
        empty = await _campaign(db, u, [])
        cids += [absent, empty]
        for cid, why in ((absent, "파트 9"), (empty, "기준값이 없습니다")):
            _, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
            await db.execute(update(AutoRun).where(AutoRun.run_ref == run.run_ref).values(campaign_id=cid))
            await db.commit()
            await db.refresh(run)
            env = await _finish(db, u, run, cases=cases)
            notes = " | ".join(env["notes"])
            assert env["verdict"] == "unknown" and why in notes and "기준값을 하나도 재지 못했습니다" in notes, notes
            assert "campaign_id 를 주면" not in notes and "기준이 정해지지 않았습니다" not in notes, notes
        _, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        env = await _finish(db, u, run, cases=cases)
        assert any("campaign_id 를 주면" in n for n in env["notes"]), env["notes"]
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_the_same_idem_key_with_another_campaign_returns_the_first_run_unchanged(db, ready):
    """같은 idem_key 로 다른 campaign_id(없는 캠페인도)를 주고 다시 내면 처음 낸 실행 그대로다 — 계약(같은 키 = 같은 실행)이고 MCP
    auto_submit · TOOLS.md 에 적었다. 판정 캠페인은 처음 것이 남는다."""
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        first_c = await _campaign(db, u, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 1.0, "unit": "MPa"}])
        other_c = await _campaign(db, u, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 2.0, "unit": "MPa"}])
        cids += [first_c, other_c]
        key = uuid.uuid4().hex * 2
        got = await drop.submit(db, u, _subject(s), "fullangle_26", key, first_c)
        run = await db.get(AutoRun, got["run_ref"])
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(status="running"))
        await db.commit()
        for again_c in (other_c, "NOPE", None):
            again = await drop.submit(db, u, _subject(s), "fullangle_26", key, again_c)
            assert again == {"run_ref": got["run_ref"], "state": "running", "created": False}, (again_c, again)
        await db.refresh(run)
        assert run.campaign_id == first_c
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_check_and_submit_refuse_a_campaign_the_caller_cannot_see(db, ready):
    """남의 캠페인 · 없는 캠페인은 missing campaign — 제출은 not_ready 로 아무것도 만들지 않는다. 내 캠페인은 실행에 남는다."""
    u, other = await _user(db), await _user(db)
    uids, cids = [u.id, other.id], []
    try:
        ready(u)
        s = await _source(db, u)
        subject = _subject(s)
        theirs = await _campaign(db, other, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 1.0, "unit": "MPa"}])
        mine = await _campaign(db, u, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 1.0, "unit": "MPa"}])
        cids += [theirs, mine]
        for bad in (theirs, "NOPE"):
            me = await db.get(User, uids[0])
            got = await drop.check(db, me, subject, "fullangle_162", bad)
            assert not got["ready"] and [m["kind"] for m in got["missing"]] == ["campaign"], got
            with pytest.raises(AutoError) as e:
                await drop.submit(db, me, subject, "fullangle_162", uuid.uuid4().hex * 2, bad)
            assert e.value.error == "not_ready"
            await db.rollback()
        me = await db.get(User, uids[0])
        assert (await drop.check(db, me, subject, "fullangle_162", mine))["ready"]
        got = await drop.submit(db, me, subject, "fullangle_162", uuid.uuid4().hex * 2, mine)
        run = await db.get(AutoRun, got["run_ref"])
        await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(status="running"))
        await db.commit()
        await db.refresh(run)
        assert run.campaign_id == mine
    finally:
        await _cleanup(uids)
        await _drop_campaigns(cids)


async def test_a_campaign_deleted_between_check_and_commit_is_not_ready_and_a_racing_duplicate_returns_its_run(db, ready, monkeypatch):
    """확인 뒤 · 커밋 전에 캠페인이 지워지면 FK 가 어긋난다 — 같은 idem_key 의 중복으로 읽어 없는 실행을 찾다 500 이던 것(검토 3차). 이제
    다시 읽어 가린다: 그 idem_key 의 실행이 있으면 중복(그 실행을 돌려준다 — 예전 그대로), 캠페인이 사라졌으면 확인과 같은 not_ready(missing
    campaign). 어느 쪽이든 실행 세션에 복사한 덱을 남기지 않는다."""
    from app.models import Campaign
    u = await _user(db)
    uid, cids = u.id, []
    try:
        ready(u)
        s = await _source(db, u)
        sid, subject = s.id, _subject(s)
        root = storage.abs_path(storage.session_rel_dir(uid, "x")).parent
        cid = await _campaign(db, u, [{"group_key": "all", "metric_axis": "von_mises", "criterion_value": 100.0, "unit": "MPa"}])
        cids.append(cid)
        real_check, after_check = drop.check, []

        async def check_then(db_, user, subject_, profile, campaign_id=None):
            out = await real_check(db_, user, subject_, profile, campaign_id)
            async with SessionLocal() as other:          # 확인이 끝난 뒤 · 커밋 전에 다른 요청이 한 일
                await after_check[-1](other)
                await other.commit()
            return out
        monkeypatch.setattr(drop, "check", check_then)

        async def erase(other):
            await other.execute(delete(Campaign).where(Campaign.id == cid))
        after_check.append(erase)
        key = uuid.uuid4().hex * 2
        with pytest.raises(AutoError) as e:
            await drop.submit(db, await db.get(User, uid), subject, "fullangle_26", key, cid)
        assert e.value.error == "not_ready" and [m["kind"] for m in e.value.extra["missing"]] == ["campaign"], e.value.extra
        await db.rollback()
        assert (await db.execute(select(AutoRun).where(AutoRun.idem_key == key))).scalar_one_or_none() is None
        assert [p for p in root.rglob("main.k") if sid not in str(p)] == [], "실행 세션에 복사한 덱이 남았다"

        racing = uuid.uuid4().hex * 2
        other_ref = uuid.uuid4().hex[:26].upper()

        async def same_key(other):                       # 같은 idem_key 를 다른 호출이 먼저 냈다
            other.add(AutoRun(run_ref=other_ref, idem_key=racing, profile="fullangle_26", subject=subject, stage="stcx",
                              created_by=uid))
        after_check.append(same_key)
        got = await drop.submit(db, await db.get(User, uid), subject, "fullangle_26", racing)
        assert got == {"run_ref": other_ref, "state": "running", "created": False}, got
        assert [p for p in root.rglob("main.k") if sid not in str(p)] == [], "부딪힌 제출이 복사한 덱이 남았다"
    finally:
        await _cleanup([uid])
        await _drop_campaigns(cids)


async def test_the_run_list_shows_my_runs_newest_first_with_their_state_and_advances_them(db, ready):
    """GET /auto/runs(콘솔 자동 파이프라인 화면 · 12-03 콘솔 UX U2) — 낸 사람의 실행만 최근 것부터 · 쪽 넘김 total · 줄마다 다섯 낱말 state ·
    detail · idem_key · subject. 끝나지 않은 실행은 status 처럼 사슬을 민다 — 안의 잡이 실패했으면 목록이 바로 failed 를 말한다."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from group_helpers import auth, client
    u, other = await _user(db), await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        k1, k2 = uuid.uuid4().hex * 2, uuid.uuid4().hex * 2
        first, run1 = await _submit(db, u, s, k1)
        second, run2 = await _submit(db, u, s, k2)
        async with client() as c:
            r = await c.get("/api/v1/auto/runs", headers=auth(u))
            assert r.status_code == 200, r.text
            page = r.json()["data"]
            assert (page["total"], page["truncated"]) == (2, False)
            assert [x["run_ref"] for x in page["items"]] == [second["run_ref"], first["run_ref"]], "최근 것부터"
            row = page["items"][1]
            assert (row["state"], row["idem_key"], row["profile"], row["subject"]) == ("running", k1, "fullangle_162", _subject(s))
            assert row["report_id"] is None and row["finished_at"] is None and row["detail"]

            # 안의 잡이 실패했다 — 목록이 사슬을 밀어 failed 와 까닭을 낸다
            await db.execute(update(Job).where(Job.id == run1.stcx_job_id).values(status="failed", error_summary="덱 반입 실패"))
            await db.commit()
            page = (await c.get("/api/v1/auto/runs", headers=auth(u))).json()["data"]
            row = next(x for x in page["items"] if x["run_ref"] == first["run_ref"])
            assert row["state"] == "failed" and "덱 반입 실패" in row["detail"] and row["finished_at"], row

            # 쪽 넘김 · 남의 목록에는 없다 · 422 · 401
            page = (await c.get("/api/v1/auto/runs", params={"limit": 1, "offset": 1}, headers=auth(u))).json()["data"]
            assert [x["run_ref"] for x in page["items"]] == [first["run_ref"]] and (page["total"], page["truncated"]) == (2, False)
            page = (await c.get("/api/v1/auto/runs", params={"limit": 1}, headers=auth(u))).json()["data"]
            assert page["truncated"] is True
            page = (await c.get("/api/v1/auto/runs", headers=auth(other))).json()["data"]
            assert all(x["run_ref"] not in (first["run_ref"], second["run_ref"]) for x in page["items"]), "남의 실행이 보였다"
            assert (await c.get("/api/v1/auto/runs", params={"limit": 0}, headers=auth(u))).status_code == 422
            assert (await c.get("/api/v1/auto/runs")).status_code == 401
            # 같은 idem_key 로 다시 내면 같은 실행 — 목록 수가 그대로다
            r = await c.post("/api/v1/auto/submit", headers=auth(u),
                             json={"subject": _subject(s), "profile": "fullangle_162", "idem_key": k2})
            assert r.json()["data"] == {"run_ref": second["run_ref"], "state": "running", "created": False}, r.text
            assert (await c.get("/api/v1/auto/runs", headers=auth(u))).json()["data"]["total"] == 2
    finally:
        await _cleanup([u, other])


async def test_a_racing_duplicate_of_someone_elses_run_is_not_found_like_the_sequential_path(db, ready, monkeypatch):
    """같은 idem_key 를 남이 그사이 먼저 냈으면(확인 뒤 · 커밋 전) 커밋이 unique 에 부딪혀 그 실행을 다시 읽는다 — 그때도 차례대로 온
    중복과 같이 부른 사람이 그 실행의 주인이거나 서비스 계정일 때만 돌려준다. 예전엔 남의 run_ref · 상태를 그대로 돌려줬다(차례대로 오면
    not_found 인데 부딪히면 보였다)."""
    u, other = await _user(db), await _user(db)
    uid, oid = u.id, other.id
    try:
        ready(u)
        s = await _source(db, u)
        subject = _subject(s)
        real_check = drop.check

        def racing(ref, key):
            async def check_then(db_, user, subject_, profile, campaign_id=None):
                out = await real_check(db_, user, subject_, profile, campaign_id)
                async with SessionLocal() as o:          # 확인이 끝난 뒤 · 커밋 전에 남이 같은 키로 냈다
                    o.add(AutoRun(run_ref=ref, idem_key=key, profile="fullangle_26", subject=subject, stage="stcx",
                                  created_by=oid))
                    await o.commit()
                return out
            return check_then

        key, ref = uuid.uuid4().hex * 2, uuid.uuid4().hex[:26].upper()
        monkeypatch.setattr(drop, "check", racing(ref, key))
        with pytest.raises(AutoError) as e:
            await drop.submit(db, await db.get(User, uid), subject, "fullangle_26", key)
        assert e.value.error == "not_found", "부딪힌 중복이 남의 실행을 돌려줬다"
        await db.rollback()

        key2, ref2 = uuid.uuid4().hex * 2, uuid.uuid4().hex[:26].upper()
        monkeypatch.setattr(drop, "check", racing(ref2, key2))
        me = await db.get(User, uid)
        monkeypatch.setattr(type(settings), "auto_service_email_set", property(lambda self: frozenset({me.email.lower()})))
        got = await drop.submit(db, me, subject, "fullangle_26", key2)
        assert got == {"run_ref": ref2, "state": "running", "created": False}, "서비스 계정은 그 실행을 받는다"
    finally:
        await _cleanup([uid, oid])


async def test_the_submitter_reads_the_report_and_outputs_of_its_run_and_the_run_session_stays_private(db, ready, monkeypatch):
    """사용자 결정 12-03 「낸 사람에게 그 리포트 읽기」 — 자동 실행을 낸 사람(created_by)은 그 실행이 낸 리포트 · 잡 · 산출 파일을 읽는다
    (콘솔 /reports/:id · 내려받기). 실행 세션은 제출 계정 소유 · 비공개 그대로 — 낸 사람에게도 세션 보기 · 세션의 리포트 · 잡 목록은
    404 다. 같은 그룹의 다른 사람은 못 읽고(세션이 따로 보이면 예전처럼 읽는다), 게이트웨이 서비스 계정은 예전 그대로다(제가 낸 실행의
    리포트도 리포트 읽기로는 못 연다 — auto_* 로 읽는다)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from group_helpers import auth, client
    g = f"AD-{uuid.uuid4().hex[:8]}"
    owner, me, mate, service = await _user(db), await _user(db), await _user(db), await _user(db)
    try:
        await db.execute(update(User).where(User.id.in_([owner.id, me.id, mate.id])).values(department=g))
        await db.commit()
        ready(owner)
        monkeypatch.setattr(type(settings), "auto_service_email_set", property(lambda self: frozenset({service.email.lower()})))

        async def run_to_done(who) -> tuple[AutoRun, str, Job, int]:
            s = await _source(db, who)
            got, run = await _submit(db, who, s, uuid.uuid4().hex * 2)
            await db.execute(update(Job).where(Job.id == run.stcx_job_id).values(external_ref={"slurm_job_id": "4242"}))
            await db.commit()
            await drop.status(db, who, got["run_ref"])
            await db.refresh(run)
            rid = uuid.uuid4().hex[:26].upper()
            rel = f"{storage.session_rel_dir(owner.id, run.run_session_id)}/sphere_report.html"
            storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
            storage.abs_path(rel).write_bytes(b"<html>run</html>")
            out = SessionFile(session_id=run.run_session_id, filename="sphere_report.html", rel_path=rel, kind="output", size_bytes=16)
            db.add(out)
            db.add(ImpactReport(id=rid, session_id=run.run_session_id, user_id=owner.id, kind="sphere", n_cases=162))
            await db.flush()
            await db.execute(update(Job).where(Job.id == run.postprocess_job_id).values(
                status="succeeded", external_ref={"report_ids": [rid]}, output_file_ids=[out.id]))
            await db.commit()
            assert (await drop.status(db, who, got["run_ref"]))["state"] == "done"
            await db.refresh(run)
            return run, rid, await db.get(Job, run.postprocess_job_id), out.id

        run, rid, pp, fid = await run_to_done(me)
        sid = run.run_session_id
        assert (await db.get(Session, sid)).user_id == owner.id and (await db.get(Session, sid)).visibility == "private"
        reads = (f"/api/v1/reports/{rid}", f"/api/v1/jobs/{pp.id}", f"/api/v1/jobs/{pp.id}/outputs", f"/api/v1/jobs/{pp.id}/logs",
                 f"/api/v1/sessions/{sid}/files/{fid}", f"/api/v1/sessions/{sid}/files/{fid}/download")
        private = (f"/api/v1/sessions/{sid}", f"/api/v1/sessions/{sid}/reports", f"/api/v1/sessions/{sid}/jobs",
                   f"/api/v1/sessions/{sid}/files")
        async with client() as c:
            async def found(u, in_session=sid) -> set:
                r = await c.get("/api/v1/reports", params={"session_id": in_session}, headers=auth(u))
                assert r.status_code == 200, r.text
                return {x["id"] for x in r.json()["data"]}

            for path in reads:
                r = await c.get(path, headers=auth(me))
                assert r.status_code == 200, (path, r.text)
            assert (await c.get(f"/api/v1/sessions/{sid}/files/{fid}/download", headers=auth(me))).content == b"<html>run</html>"
            assert [f["id"] for f in (await c.get(f"/api/v1/jobs/{pp.id}/outputs", headers=auth(me))).json()["data"]] == [fid]
            assert await found(me) == {rid}, "낸 사람의 찾기가 상세와 같은 술어가 아니다"
            for path in private:
                assert (await c.get(path, headers=auth(me))).status_code == 404, ("실행 세션이 낸 사람에게 열렸다", path)
            for path in reads + private:
                assert (await c.get(path, headers=auth(mate))).status_code == 404, ("같은 그룹이 남의 실행을 읽었다", path)
            assert await found(mate) == set()
            # 게이트웨이 서비스 계정 — 제가 낸 실행이어도 리포트 · 산출 읽기는 예전 그대로(못 연다). 실행은 auto_* 로 모두 읽는다
            run2, rid2, pp2, fid2 = await run_to_done(service)
            for path in (f"/api/v1/reports/{rid2}", f"/api/v1/jobs/{pp2.id}/outputs",
                         f"/api/v1/sessions/{run2.run_session_id}/files/{fid2}/download", f"/api/v1/reports/{rid}"):
                assert (await c.get(path, headers=auth(service))).status_code == 404, ("서비스 계정의 읽기가 넓어졌다", path)
            assert await found(service, run2.run_session_id) == set(), "서비스 계정의 찾기가 넓어졌다"
            assert (await drop.status(db, service, run.run_ref))["state"] == "done"
            # 세션이 따로 보이면(같은 그룹 공개) 같은 그룹은 예전처럼 읽는다
            await db.execute(update(Session).where(Session.id == sid).values(visibility="department"))
            await db.commit()
            assert (await c.get(f"/api/v1/reports/{rid}", headers=auth(mate))).status_code == 200
            assert await found(mate) == {rid}
    finally:
        await _cleanup([owner, me, mate, service])


async def test_one_run_that_cannot_advance_does_not_take_the_whole_list_down(db, ready, monkeypatch):
    """GET /auto/runs 는 이 쪽의 끝나지 않은 실행마다 사슬을 민다 — 하나가 깨지면 그 실행만 되돌리고 그 줄에 advance_error 를 실어 마지막
    상태로 낸다. 예전엔 한 실행의 예외가 목록 전체를 500 으로 만들었다(검토 12-04)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from group_helpers import auth, client
    u = await _user(db)
    try:
        ready(u)
        s = await _source(db, u)
        first, _ = await _submit(db, u, s, uuid.uuid4().hex * 2)
        second, _ = await _submit(db, u, s, uuid.uuid4().hex * 2)
        real = drop.advance

        async def flaky(d, run):
            if run.run_ref == second["run_ref"]:          # 새 것(목록의 첫 줄)이 깨진다 — 되돌린 뒤 다음 실행도 밀어야 한다
                raise RuntimeError("사슬이 깨졌다(시험)")
            return await real(d, run)
        monkeypatch.setattr(drop, "advance", flaky)
        async with client() as c:
            r = await c.get("/api/v1/auto/runs", headers=auth(u))
            assert r.status_code == 200, r.text
            rows = {x["run_ref"]: x for x in r.json()["data"]["items"]}
            assert [x["run_ref"] for x in r.json()["data"]["items"]] == [second["run_ref"], first["run_ref"]]
            assert "RuntimeError" in rows[second["run_ref"]]["advance_error"] and rows[second["run_ref"]]["state"] == "running"
            assert "advance_error" not in rows[first["run_ref"]] and rows[first["run_ref"]]["state"] == "running"
    finally:
        await _cleanup([u])


async def test_kpis_carry_the_contract_shape_beside_the_unchanged_metrics(db, ready):
    """auto_result 의 kpis — 포털 이월 계약 §7 꼴(사용자 결정 12-12 DF-RL 5 「이름 axis_partN · criterion {op: "<", value} — 지금 판정 경계
    그대로 · metrics 목록은 그대로」). 무리 이름 · 못 잰 기준 줄은 forks D2 (가)(사용자 확인 전) — 이름은 늘 [a-z0-9_]{1,40}."""
    import re as _re
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        cases = [{"1": {"peak_stress": 300.0, "peak_plastic_strain": 0.01}, "2": {"peak_stress": 90.0}},
                 {"1": {"peak_stress": 812.5, "peak_plastic_strain": 0.02}, "2": {"peak_stress": 120.0}}]
        long_key = "Back-Cover " + "x" * 40
        cid = await _campaign(db, u, [
            {"part_id": 1, "metric_axis": "von_mises", "criterion_value": 800.0, "unit": "MPa"},
            {"part_id": 1, "metric_axis": "von_mises", "criterion_value": 900.0, "unit": "MPa", "failure_mode": "항복"},
            {"group_key": "all", "metric_axis": "effective_plastic_strain", "criterion_value": 0.05, "unit": ""},
            {"group_key": "Back-Cover", "metric_axis": "von_mises", "criterion_value": 120.0, "unit": "MPa"},
            {"group_key": long_key, "metric_axis": "von_mises", "criterion_value": 500.0, "unit": "MPa"},
            {"group_key": "ghost", "metric_axis": "von_mises", "criterion_value": 1.0, "unit": "MPa"}],
            groups=[{"group_key": "Back-Cover", "label": "뒤", "part_ids": [2], "part_key": None},
                    {"group_key": long_key, "label": "긴", "part_ids": [1, 2], "part_key": None}])
        cids.append(cid)
        _, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(AutoRun).where(AutoRun.run_ref == run.run_ref).values(campaign_id=cid))
        await db.commit()
        await db.refresh(run)
        env = await _finish(db, u, run, cases=cases)
        k = env["kpis"]
        assert set(k) == {"von_mises_part1", "von_mises_part1_2", "effective_plastic_strain_all", "von_mises_back_cover",
                          "von_mises_group2", "von_mises_ghost"}, sorted(k)
        assert all(_re.fullmatch(r"[a-z0-9_]{1,40}", n) for n in k), sorted(k)
        assert k["von_mises_part1"] == {"value": 812.5, "unit": "MPa", "criterion": {"op": "<", "value": 800.0}, "verdict": "fail",
                                        "where": {"pid": 1, "run": "Run_1"}}
        assert k["von_mises_part1_2"]["verdict"] == "pass" and k["von_mises_part1_2"]["criterion"]["value"] == 900.0
        assert (k["effective_plastic_strain_all"]["value"], k["effective_plastic_strain_all"]["verdict"],
                k["effective_plastic_strain_all"]["unit"]) == (0.02, "pass", "-")
        # 같으면 fail(지금 판정 경계 그대로 — op "<")
        assert k["von_mises_back_cover"] == {"value": 120.0, "unit": "MPa", "criterion": {"op": "<", "value": 120.0},
                                             "verdict": "fail", "where": {"pid": 2, "run": "Run_1"}}
        assert k["von_mises_group2"]["value"] == 812.5 and k["von_mises_group2"]["where"] == {"pid": 1, "run": "Run_1"}
        g = k["von_mises_ghost"]
        assert g["value"] is None and g["verdict"] == "unknown" and "ghost" in g["reason"] and "where" not in g
        # metrics 목록은 그대로(쌍점 이름 · 못 잰 기준은 notes 에만)
        names = [x["name"] for x in env["metrics"] if x.get("limit") is not None]
        assert "von_mises:part1" in names and "von_mises:Back-Cover" in names and not any("ghost" in n for n in names)
        assert env["verdict"] == "fail"
        # 캠페인 없이 낸 실행 — kpis 는 빈 객체
        _, run2 = await _submit(db, u, s, uuid.uuid4().hex * 2)
        env2 = await _finish(db, u, run2, cases=cases)
        assert env2["kpis"] == {} and env2["verdict"] == "unknown"
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_kpi_names_do_not_let_a_group_take_a_part_name_and_unmeasured_units_are_null_rows(db, ready):
    """무리 키가 part<N> 꼴이면 group<차례>(검토 D10 — 파트 1 이 _2 로 밀리던 것) · 다른 무리가 같은 이름으로 줄면 group<차례>(K1) · 단위계를 몰라
    못 잰 응력 기준도 value null · reason 줄(K2)."""
    u = await _user(db)
    cids = []
    try:
        ready(u)
        s = await _source(db, u)
        cases = [{"1": {"peak_stress": 300.0, "peak_plastic_strain": 0.01}, "2": {"peak_stress": 90.0, "peak_plastic_strain": 0.02}}]
        groups = [{"group_key": "part1", "label": "무리 part1", "part_ids": [2], "part_key": None},
                  {"group_key": "Back-Cover", "label": "뒤", "part_ids": [2], "part_key": None},
                  {"group_key": "back cover", "label": "뒤 2", "part_ids": [1], "part_key": None}]
        cid = await _campaign(db, u, [
            {"group_key": "part1", "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""},
            {"part_id": 1, "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""},
            {"group_key": "Back-Cover", "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""},
            {"group_key": "back cover", "metric_axis": "effective_plastic_strain", "criterion_value": 0.5, "unit": ""},
            {"part_id": 1, "metric_axis": "von_mises", "criterion_value": 100.0, "unit": "MPa"}], groups=groups)
        cids.append(cid)
        _, run = await _submit(db, u, s, uuid.uuid4().hex * 2)
        await db.execute(update(AutoRun).where(AutoRun.run_ref == run.run_ref).values(campaign_id=cid))
        await db.commit()
        await db.refresh(run)
        env = await _finish(db, u, run, cases=cases, unit_system={"id": "ton-mm-ms", "detected": True})
        k = env["kpis"]
        assert set(k) == {"effective_plastic_strain_group1", "effective_plastic_strain_part1", "effective_plastic_strain_back_cover",
                          "effective_plastic_strain_group3", "von_mises_part1"}, sorted(k)
        assert k["effective_plastic_strain_part1"]["where"]["pid"] == 1 and k["effective_plastic_strain_group1"]["where"]["pid"] == 2
        vm = k["von_mises_part1"]
        assert vm["value"] is None and vm["verdict"] == "unknown" and "MPa" in vm["reason"] and vm["criterion"] == {"op": "<", "value": 100.0}
    finally:
        await _cleanup([u])
        await _drop_campaigns(cids)


async def test_any_part_n_group_key_stays_off_the_part_names():
    """검토 W5 — 무리 키가 어느 part<N> 꼴이든(part1 만이 아니다 · 대소문자 무관) group<차례> 이고, part 로 시작할 뿐인 키는 그대로다."""
    groups = [{"group_key": "x"}, {"group_key": "Part12"}, {"group_key": "part7"}, {"group_key": "parts"}, {"group_key": "part3b"}]
    assert drop._kpi_name("von_mises", {"group_key": "Part12"}, groups, {}) == "von_mises_group2"
    assert drop._kpi_name("von_mises", {"group_key": "part7"}, groups, {}) == "von_mises_group3"
    assert drop._kpi_name("von_mises", {"group_key": "parts"}, groups, {}) == "von_mises_parts"
    assert drop._kpi_name("von_mises", {"group_key": "part3b"}, groups, {}) == "von_mises_part3b"
    assert drop._kpi_name("von_mises", {"part_id": 12}, groups, {}) == "von_mises_part12"
