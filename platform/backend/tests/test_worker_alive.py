# 워커 고리의 심장 박동(system/status) · 대기 잡의 즉시 취소와, 워커가 집는 순간과 겹친 취소를 시험한다
"""시험 앱에는 워커가 없다(lifespan 을 돌리지 않는다) — 고리가 필요한 시험은 바깥 일을 가짜로 바꿔 직접 띄운다. 겹치는 순간은 잠을 자서
맞추지 않고, 한쪽의 커밋을 붙잡아 두고 다른 쪽이 그 줄에 닿은 것을 본 뒤에 놓는다."""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import pytest_asyncio
import ulid
from sqlalchemy import delete, select, text, update

from app.config import settings
from app.database import SessionLocal
from app.models import Job, Recipe, RecipeRun, RecipeVersion, Session
from app.modules.changes import services as changes
from app.worker import runner_loop as rl
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

OLDEST = datetime(2000, 1, 1, tzinfo=timezone.utc)             # 집기는 가장 오래된 대기 잡부터다 — 이 시험의 잡이 먼저 집히게


async def queued(db, u, n: int = 1, *, behind: bool = False) -> list[str]:
    """대기 잡 n 개 — 세션 하나에 하나씩(같은 세션의 잡은 줄을 선다). behind 면 그 세션에서 도는 잡이 앞에 있다."""
    ids = []
    for _ in range(n):
        s = Session(id=ulid.new().str, user_id=u.id, name="q", storage_path="")
        db.add(s)
        await db.flush()
        for status in (("running",) if behind else ()) + ("queued",):
            j = Job(id=ulid.new().str, session_id=s.id, user_id=u.id, operation="info", args={"mesh_file": "m.k"}, status=status, created_at=OLDEST)
            db.add(j)
        ids.append(j.id)
    await db.commit()
    return ids


async def state(jid: str) -> tuple[str, bool]:
    """(상태, 끝난 시각이 있나)"""
    async with SessionLocal() as s:
        row = (await s.execute(select(Job.status, Job.finished_at).where(Job.id == jid))).one()
    return row[0], row[1] is not None


async def claim(s, mine: list[str], one=None) -> str | None:
    """한 번 집는다 — 남의 잡(DB 를 나눠 쓰는 다른 시험)을 집었으면 도로 놓는다. one 은 고리의 집기를 이것으로 바꿔 놓은 시험이 주는 진짜 집기다."""
    jid = await (one or rl._claim_one)(s)
    if jid is None or jid in mine:
        return jid
    await s.execute(update(Job).where(Job.id == jid).values(status="queued", started_at=None))
    await s.commit()
    return None


def hold_commit(s) -> tuple[asyncio.Event, asyncio.Event]:
    """이 DB 세션의 커밋을 붙잡는다 — (커밋 앞에 닿았다, 놓는다)."""
    reached, gate, commit = asyncio.Event(), asyncio.Event(), s.commit

    async def held():
        reached.set()
        await gate.wait()
        await commit()
    s.commit = held
    return reached, gate


async def until(ready, limit: float = 15.0) -> None:
    end = asyncio.get_running_loop().time() + limit
    while not await ready():
        assert asyncio.get_running_loop().time() < end, f"{limit:g}초 안에 서지 않았다"
        await asyncio.sleep(0.02)


async def end_loop() -> None:
    rl._stop.set()
    if rl._worker_task is not None:
        await asyncio.wait([rl._worker_task], timeout=10)


@pytest_asyncio.fixture(loop_scope="session")
async def quiet_loop(monkeypatch):
    """바깥 일(외부 잡 · 예약 · 자동 실행 · 기준정보 받기 · 고아 정리)을 끈 고리 — 공유 DB 의 남의 잡을 건드리지 않는다. 가짜를 되돌리기
    전에 고리를 세운다(남으면 진짜 집기로 남의 잡을 돌린다)."""
    from app.modules.auto import drop as auto_drop
    from app.worker import postprocess_return

    async def noop(*_a, **_k):
        return 0
    for mod, name in ((rl, "reconcile_orphans"), (rl, "_poll_external_once"), (postprocess_return, "poll_due"), (auto_drop, "advance_due")):
        monkeypatch.setattr(mod, name, noop)
    monkeypatch.setattr(rl.plm_sync, "enabled", lambda: False)
    monkeypatch.setattr(rl, "_worker_task", None)
    monkeypatch.setattr(rl, "_beat_at", None, raising=False)
    yield monkeypatch
    await end_loop()
    rl._stop.clear()


async def test_a_queued_job_is_canceled_at_once_without_a_worker(db, monkeypatch):
    """워커가 없어도, 같은 세션에서 긴 잡이 앞에 돌고 있어도 — 예전에는 워커가 그 잡을 집을 때까지 queued 였다."""
    async def no_fence(_db):
        return datetime.max.replace(tzinfo=timezone.utc), ""
    monkeypatch.setattr(changes, "_horizon", no_fence)                         # 방금 적힌 사건도 바로 보게(울타리는 test_changes_fence.py)
    u = await make_user(db)
    try:
        [jid] = await queued(db, u, behind=True)
        async with client() as c:
            r = await c.post(f"/api/v1/jobs/{jid}/cancel", headers=auth(u))
            assert r.status_code == 200 and r.json()["message"] == "취소됨", r.text
            assert await state(jid) == ("canceled", True)
            assert jid not in rl._CANCELED                                     # 멈출 자식이 없다 — 표를 남기지 않는다
            events = (await c.get("/api/v1/changes", headers=auth(u))).json()["data"]["events"]
            assert [e["id"] for e in events if e["event"] == changes.JOB_FINISHED] == [jid], events     # 끝난 시각이 있어야 난다
            assert (await c.post(f"/api/v1/jobs/{jid}/cancel", headers=auth(u))).status_code == 409
        left = (await db.execute(select(Job.status).where(Job.user_id == u.id, Job.id != jid))).scalars().all()
        assert left == ["running"]                                             # 앞에서 도는 잡은 그대로다
    finally:
        await drop(u)


async def test_a_canceled_queued_recipe_ends_its_run_too(db):
    """잡만 끝내면 실행 목록에는 queued 로 남고 끝 알림(recipe_run.finished)도 나지 않는다."""
    u, name = await make_user(db), f"r_{ulid.new().str.lower()}"
    recipe = Recipe(name=name, created_by=u.id)
    try:
        jid, other = await queued(db, u, 2)
        db.add(recipe)
        await db.flush()
        v = RecipeVersion(recipe_id=recipe.id, version=1, code="def run(r, p): return {}", code_sha256="0" * 64, created_by=u.id)
        db.add(v)
        await db.flush()
        runs = [RecipeRun(id=ulid.new().str, recipe_id=recipe.id, version_id=v.id, version=1, job_id=j, user_id=u.id, status="queued") for j in (jid, other)]
        db.add_all(runs)
        await db.commit()
        assert await rl.cancel_queued(db, jid) is True
        for r in runs:
            await db.refresh(r)
        assert [(r.status, r.finished_at is not None) for r in runs] == [("canceled", True), ("queued", False)]     # 다른 잡의 실행은 그대로다
    finally:
        await db.rollback()
        await db.refresh(u)
        await db.execute(delete(Recipe).where(Recipe.name == name))
        await db.commit()
        await drop(u)


async def test_deleting_a_session_does_not_wait_for_a_worker_that_is_not_there(db, monkeypatch):
    """대기 잡만 있는 세션은 바로 지운다 — 예전에는 워커가 멈춰 있으면 상한(8초)까지 기다렸다."""
    from app.modules.sessions import services as sessions
    u = await make_user(db)
    try:
        jid = (await queued(db, u))[0]
        sid = (await db.get(Job, jid)).session_id
        began = asyncio.get_running_loop().time()
        assert await sessions._stop_live_jobs(sid) == []
        assert asyncio.get_running_loop().time() - began < 2 and await state(jid) == ("canceled", True)
        assert jid not in rl._CANCELED
    finally:
        await drop(u)


async def test_a_job_claimed_while_it_is_being_canceled_is_stopped_not_lost(db, quiet_loop):
    """워커가 집어 커밋하기 직전에 취소가 왔다 — 취소는 그 줄에서 기다렸다가 도는 잡으로 다루고, 고리는 그 잡을 돌리지 않고 끝낸다."""
    async def waiting() -> bool:
        async with SessionLocal() as s:
            return bool((await s.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock' "
                "AND query LIKE 'UPDATE jobs %'"))).scalar_one())
    u = await make_user(db)
    try:
        [jid] = await queued(db, u)
        async with SessionLocal() as s, client() as c:
            reached, gate = hold_commit(s)
            took = asyncio.create_task(rl._claim_one(s))
            await asyncio.wait_for(reached.wait(), 15)
            ask = asyncio.create_task(c.post(f"/api/v1/jobs/{jid}/cancel", headers=auth(u)))

            async def met():
                return ask.done() or await waiting()
            await until(met)
            assert not ask.done(), "아직 queued 로 읽히는 잡을 취소했다고 답했다"
            gate.set()
            assert await took == jid
            r = await asyncio.wait_for(ask, 15)
        assert r.status_code == 200 and r.json()["message"] == "취소 요청됨", r.text
        assert await state(jid) == ("running", False) and jid in rl._CANCELED

        given, ran = [jid], []                                                 # 고리가 이 잡을 막 집은 자리부터 이어 돈다

        async def claimed(_db):
            return given.pop() if given else None

        async def execute(j):
            ran.append(j)
        quiet_loop.setattr(rl, "_claim_one", claimed)
        quiet_loop.setattr(rl, "_execute", execute)
        rl.start_worker()

        async def ended():
            return await state(jid) == ("canceled", True)
        await until(ended)
        await end_loop()
        assert ran == [] and jid not in rl._CANCELED
    finally:
        rl._CANCELED.clear()
        await drop(u)


async def test_a_job_being_canceled_is_not_claimed(db):
    """반대 차례 — 취소가 아직 커밋하지 않은 줄을 워커는 기다리지 않고 지나치고, 커밋한 뒤에도 집지 않는다."""
    u = await make_user(db)
    try:
        [jid] = await queued(db, u)
        async with SessionLocal() as s, SessionLocal() as w:
            reached, gate = hold_commit(s)
            cancel = asyncio.create_task(rl.cancel_queued(s, jid))
            await asyncio.wait_for(reached.wait(), 15)
            assert await asyncio.wait_for(claim(w, [jid]), 15) is None
            gate.set()
            assert await cancel is True
            assert await claim(w, [jid]) is None
        assert await state(jid) == ("canceled", True)
    finally:
        await drop(u)


async def test_no_cancel_is_lost_when_workers_and_cancels_run_together(db):
    """집는 쪽 셋과 취소(잡마다 두 번)가 한꺼번에 돈다 — 잡마다 한쪽만 이기고, 200 을 받은 취소는 끝냈거나 멈출 표를 남겼다."""
    u = await make_user(db)
    try:
        ids = await queued(db, u, 40)
        took: list[str] = []

        async def worker():
            async with SessionLocal() as s:
                while (jid := await claim(s, ids)) is not None:
                    took.append(jid)

        async def ask(c, jid) -> tuple[str, int, str | None]:
            r = await c.post(f"/api/v1/jobs/{jid}/cancel", headers=auth(u))
            return jid, r.status_code, r.json().get("message") if r.status_code == 200 else None
        async with client() as c:
            asks = await asyncio.gather(*(ask(c, j) for j in ids for _ in range(2)), *(worker() for _ in range(3)))
        got = {j: sorted((s, m or "") for i, s, m in asks[:80] if i == j) for j in ids}
        canceled = {j for j in ids if got[j] == [(200, "취소됨"), (409, "")]}
        stopping = {j for j in ids if got[j] == [(200, "취소 요청됨")] * 2}
        assert canceled | stopping == set(ids), got
        assert stopping == set(took) and len(took) == len(stopping)
        assert {j: (await state(j))[0] for j in ids} == {j: "canceled" if j in canceled else "running" for j in ids}
        assert stopping <= rl._CANCELED and canceled.isdisjoint(rl._CANCELED)
    finally:
        rl._CANCELED.clear()
        await drop(u)


async def test_the_status_says_whether_the_worker_beats(db, quiet_loop, caplog):
    async def nothing(_db):
        return None

    async def dies():
        raise OSError("Connect call failed")
    quiet_loop.setattr(rl, "_claim_one", nothing)
    u = await make_user(db)
    try:
        async with client() as c:
            async def worker() -> dict:
                r = await c.get("/api/v1/system/status", headers=auth(u))
                assert r.status_code == 200, r.text
                return r.json()["data"]["worker"]
            w = await worker()                                                 # 워커 없이 뜬 서버
            assert {"concurrency", "queued", "running"} <= set(w)
            assert (w["alive"], w["last_beat_at"], w["beat_age_s"]) == (False, None, None) and "워커가 없습니다" in w["note"]

            rl.start_worker()

            async def beating():
                return (await worker())["last_beat_at"] is not None
            await until(beating)
            first = await worker()
            assert first["alive"] is True and first["note"] is None and 0 <= first["beat_age_s"] < 10

            async def again():
                return (await worker())["last_beat_at"] > first["last_beat_at"]
            await until(again)                                                 # 할 일이 없어도 다시 뛴다

            await end_loop()
            last = (await worker())["last_beat_at"]
            quiet_loop.setattr(rl, "_loop", dies)                              # 고리가 예외로 끝났다 — API 는 계속 답한다
            rl.start_worker()
            await asyncio.sleep(0.3)
            w = await worker()
            assert w["alive"] is False and "OSError" in w["note"] and "Connect call" not in w["note"], w     # 예외 글은 로그에만 있다
            assert w["last_beat_at"] == last and w["beat_age_s"] >= 0.3
            assert [r.exc_info[1].args for r in caplog.records if "worker loop died" in r.getMessage()] == [("Connect call failed",)]
    finally:
        await drop(u)


async def test_a_broken_database_connection_does_not_end_the_worker(quiet_loop, caplog):
    """기동 때 고아를 닫다가, 또 잡을 집다가 DB 와 끊겨도 고리는 다시 해 본다 — 예전에는 한 번에 끝나 API 를 다시 띄울 때까지 잡이 쌓였다."""
    broken, jobs, ran, seen = 3, ["J1"], [], []

    class NoDb:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *exc):
            return False

    async def orphans():
        seen.append("orphans")
        if len(seen) == 1:
            raise OSError("Connect call failed")

    async def pick(_db):
        nonlocal broken
        seen.append("claim")
        if broken:
            broken -= 1
            state = rl.worker_state()
            assert state["alive"] is True and (state["note"] is None or "DB 에 닿지 못해" in state["note"])
            raise OSError("Connect call failed")
        return jobs.pop(0) if jobs else None

    async def unclaim(_db, since):
        seen.append("unclaim")

    async def execute(jid):
        ran.append(jid)
    for name, fake in (("SessionLocal", NoDb), ("reconcile_orphans", orphans), ("_claim_one", pick), ("_unclaim", unclaim), ("_execute", execute),
                       ("_DB_RETRY_SEC", 0.02), ("_db_fails", 0)):
        quiet_loop.setattr(rl, name, fake)
    rl.start_worker()

    async def done():
        return ran == ["J1"] and rl.worker_state()["note"] is None
    await until(done)
    assert seen[:9] == ["orphans", "orphans", "claim", "unclaim", "claim", "unclaim", "claim", "unclaim", "claim"], seen
    assert rl.worker_state()["alive"] is True
    # 끊긴 동안 같은 줄로 로그를 채우지 않는다 — 처음 한 번과 돌아온 때
    said = [r.getMessage() for r in caplog.records if r.getMessage().startswith("worker: ")]
    assert len(said) == 2 and "closing orphaned jobs failed (1 in a row)" in said[0] and "answers again after 4 failure(s)" in said[1], said


async def test_a_job_that_crashes_while_the_database_is_away_is_closed_later(db, quiet_loop):
    """DB 가 끊겨 깨진 잡은 그 실패도 적지 못한다 — 예전에는 API 를 다시 띄울 때까지 running 이라 같은 세션의 다음 잡이 서 있었다."""
    u, ran, away = await make_user(db), [], []
    recipe = Recipe(name=f"r_{ulid.new().str.lower()}", created_by=u.id)
    try:
        first = (await queued(db, u))[0]
        after = Job(id=ulid.new().str, session_id=(await db.get(Job, first)).session_id, user_id=u.id, operation="info", args={}, status="queued", created_at=OLDEST + timedelta(days=1))
        db.add_all([after, recipe])
        await db.flush()
        v = RecipeVersion(recipe_id=recipe.id, version=1, code="def run(r, p): return {}", code_sha256="0" * 64, created_by=u.id)
        db.add(v)
        await db.flush()
        run = RecipeRun(id=ulid.new().str, recipe_id=recipe.id, version_id=v.id, version=1, job_id=first, user_id=u.id, status="running")
        db.add(run)
        await db.commit()
        mine, real, real_claim = [first, after.id], rl.SessionLocal, rl._claim_one

        def local():
            if away:
                away.pop()
                raise OSError("Connect call failed")
            return real()

        async def execute(jid):
            ran.append(jid)
            if jid == first:
                away.extend([1, 1, 1])                                         # 실패를 적는 것 · 다음 두 번까지 끊겨 있다
                raise OSError("connection was closed in the middle of operation")
        for name, fake in (("SessionLocal", local), ("_execute", execute), ("_DB_RETRY_SEC", 0.02), ("_db_fails", 0), ("_claim_one", lambda s: claim(s, mine, real_claim))):
            quiet_loop.setattr(rl, name, fake)
        rl.start_worker()

        async def done():
            return ran == [first, after.id]
        await until(done)
        assert await state(first) == ("failed", True) and rl._unrecorded == {}
        async with SessionLocal() as s:
            job, r = await s.get(Job, first), await s.get(RecipeRun, run.id)
            assert job.error_summary.startswith("worker exception: ") and (r.status, r.error, r.finished_at is not None) == ("failed", job.error_summary, True)
    finally:
        await end_loop()
        await db.rollback()
        await db.execute(delete(Recipe).where(Recipe.id == recipe.id))
        await db.commit()
        await drop(u)


async def test_a_job_whose_claim_was_never_answered_is_still_run(db, quiet_loop):
    """집기는 DB 에 남았는데 답이 오다 끊긴 잡 — 돌리는 이가 없는 채 running 으로 남아 그 세션을 막지 않는다."""
    u, claims, ran = await make_user(db), [], []
    try:
        mine = (await queued(db, u))[0]
        behind = (await queued(db, u, behind=True))[0]                         # 앞서 돌던 잡은 건드리지 않는다
        real = rl._claim_one

        async def pick(s):
            if len(claims) >= 2:
                return None
            claims.append(await real(s))
            if len(claims) == 1:
                raise OSError("connection was closed in the middle of operation")
            return claims[-1]

        async def execute(jid):
            ran.append(jid)
        quiet_loop.setattr(rl, "_claim_one", pick)
        quiet_loop.setattr(rl, "_execute", execute)
        quiet_loop.setattr(rl, "_DB_RETRY_SEC", 0.02)
        quiet_loop.setattr(rl, "_db_fails", 0)
        rl.start_worker()

        async def both():
            return len(claims) == 2 and len(ran) == 1
        await until(both)
        assert claims == [mine, mine] and ran == [mine]
        async with SessionLocal() as s:
            front = (await s.execute(select(Job.status).where(Job.session_id == (await s.get(Job, behind)).session_id, Job.id != behind))).scalar_one()
        assert front == "running" and (await state(behind))[0] == "queued"
    finally:
        await end_loop()
        await drop(u)


async def test_the_heart_beats_while_every_slot_is_busy(quiet_loop):
    """긴 잡이 자리를 다 채워도 워커가 멈춘 것처럼 보이지 않고, 자리가 없는 잡은 집지 않는다(queued 로 남아 취소가 바로 된다)."""
    jobs, busy, started = ["J1", "J2"], asyncio.Event(), []

    class NoDb:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *exc):
            return False

    async def pick(_db):
        return jobs.pop(0) if jobs else None

    async def execute(jid):
        started.append(jid)
        await busy.wait()
    quiet_loop.setattr(settings, "worker_concurrency", 1)
    quiet_loop.setattr(rl, "SessionLocal", NoDb)
    quiet_loop.setattr(rl, "_claim_one", pick)
    quiet_loop.setattr(rl, "_execute", execute)
    rl.start_worker()
    try:
        async def one_runs():
            return started == ["J1"]
        await until(one_runs)
        since = datetime.now(timezone.utc)

        async def beats_on():
            return rl.worker_state()["alive"] and rl._beat_at > since + timedelta(seconds=2)
        await until(beats_on)
        assert started == ["J1"] and jobs == ["J2"]
        busy.set()                                                             # 자리가 나면 다음 잡이 뜬다

        async def both_ran():
            return started == ["J1", "J2"]
        await until(both_ran)
    finally:
        busy.set()
