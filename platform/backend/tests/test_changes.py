# 바뀐 것 목록(GET /changes · 포털 공통 계약 R1) — 차례 · 같은 시각에서 쪽 넘기기(겹침 · 빠짐 없음) · 종류 거르기 · 시야 · truncated · 틀린 커서
"""계획 docs/01-plan/features/finish-all-1203.plan.md 갈래 α(B1).

공유 시험 DB 라 사건을 먼 앞날의 이 시험만의 창(`since`)에 둔다 — 다른 시험이 남긴 행(지금 시각)은 창 밖이라 쪽을 견줄 수 있다.
시각을 정해 넣으려고 행을 DB 에 바로 쓴다(세션 · 파일 · 잡 · 리포트 · 캠페인 런 · 자동 실행 · 레시피 실행).
"""
from __future__ import annotations

import base64
import json
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid
from sqlalchemy import delete, update

from app.config import settings
from app.database import SessionLocal
from app.models import (AutoRun, Campaign, CampaignRun, ImpactReport, Job, Recipe, RecipeRun, RecipeVersion, Session,
                        SessionFile, User)
from app.modules.changes import services as svc
from app.shared import storage
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
API = "/api/v1/changes"


@pytest.fixture(autouse=True)
def _no_fence(monkeypatch):
    """이 파일의 사건은 먼 앞날에 둔다 — 울타리(읽은 때 − 1초 · 열린 트랜잭션의 시작)는 늘 그 앞이라 모두 미뤄진다. 차례 · 쪽 · 시야
    시험이므로 울타리를 걷는다(울타리는 test_changes_fence.py)."""
    async def open_ended(db):
        return datetime.max.replace(tzinfo=timezone.utc), ""
    monkeypatch.setattr(svc, "_horizon", open_ended)


def _window() -> datetime:
    """이 시험만의 창 — 먼 앞날의 아무 때(다른 시험의 행은 지금 시각이라 창 밖이다)."""
    return datetime(2090, 1, 1, tzinfo=timezone.utc) + timedelta(days=random.randrange(3650), seconds=random.randrange(86400))


def _dept() -> str:
    return f"CHG-{uuid.uuid4().hex[:10]}"


class _Rows:
    """시험이 DB 에 바로 쓴 행 — 사용자를 지우면 세션 · 파일 · 잡 · 리포트 · 캠페인은 FK 로 함께 가고, 자동 실행 · 레시피는 여기서 지운다."""

    def __init__(self):
        self.recipes: list[int] = []
        self.auto_runs: list[str] = []

    async def session(self, owner: User, at: datetime, *, visibility="private") -> str:
        sid = ulid.new().str
        async with SessionLocal() as db:
            db.add(Session(id=sid, user_id=owner.id, name=f"chg-{sid[-6:]}", storage_path=storage.session_rel_dir(owner.id, sid),
                           visibility=visibility, created_at=at))
            await db.commit()
        return sid

    async def file(self, sid: str, at: datetime, *, kind="input") -> str:
        async with SessionLocal() as db:
            f = SessionFile(session_id=sid, filename=f"f-{uuid.uuid4().hex[:6]}.k", rel_path=f"x/{uuid.uuid4().hex}", kind=kind,
                            size_bytes=7, created_at=at)
            db.add(f)
            await db.commit()
            return str(f.id)

    async def job(self, sid: str, user: User, finished: datetime | None, *, status="succeeded") -> str:
        jid = ulid.new().str
        async with SessionLocal() as db:
            db.add(Job(id=jid, session_id=sid, user_id=user.id, operation="info", args={}, status=status, finished_at=finished))
            await db.commit()
        return jid

    async def report(self, sid: str, user: User, at: datetime) -> str:
        rid = ulid.new().str
        async with SessionLocal() as db:
            db.add(ImpactReport(id=rid, session_id=sid, user_id=user.id, kind="sphere", label="chg", created_at=at))
            await db.commit()
        return rid

    async def campaign_run(self, owner: User, at: datetime, report_id: str | None) -> str:
        cid = ulid.new().str
        async with SessionLocal() as db:
            db.add(Campaign(id=cid, created_by=owner.id, name=f"chg-{cid}"))
            await db.flush()
            r = CampaignRun(campaign_id=cid, run_key="k1", report_id=report_id, ingest_state="received", ingested_at=at)
            db.add(r)
            await db.commit()
            return str(r.id)

    async def auto_run(self, owner: User, finished: datetime, run_session_id: str | None = None) -> str:
        ref = ulid.new().str
        async with SessionLocal() as db:
            db.add(AutoRun(run_ref=ref, idem_key=uuid.uuid4().hex * 2, profile="p", subject={}, stage="done",
                           created_by=owner.id, finished_at=finished, run_session_id=run_session_id))
            await db.commit()
        self.auto_runs.append(ref)
        return ref

    async def recipe_run(self, owner: User, sid: str, finished: datetime) -> str:
        run_id = ulid.new().str
        async with SessionLocal() as db:
            rc = Recipe(name=f"chg_{uuid.uuid4().hex[:12]}", created_by=owner.id)
            db.add(rc)
            await db.flush()
            v = RecipeVersion(recipe_id=rc.id, version=1, code="def run(r, p):\n    return {}\n", code_sha256="0" * 64)
            db.add(v)
            await db.flush()
            db.add(RecipeRun(id=run_id, recipe_id=rc.id, version_id=v.id, version=1, session_id=sid, user_id=owner.id,
                             status="succeeded", finished_at=finished))
            await db.commit()
            self.recipes.append(rc.id)
        return run_id

    async def clear(self, *users: User):
        async with SessionLocal() as db:
            if self.auto_runs:
                await db.execute(delete(AutoRun).where(AutoRun.run_ref.in_(self.auto_runs)))
            if self.recipes:
                await db.execute(delete(Recipe).where(Recipe.id.in_(self.recipes)))
            await db.commit()
        await drop(*users)


async def _page(c, u: User, since: datetime, **params) -> dict:
    r = await c.get(API, params={"since": since.isoformat(), **params}, headers=auth(u))
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _by_event(events: list[dict]) -> dict[tuple[str, str], dict]:
    """(사건, id) 로 찾는 표 — 파일과 캠페인 런의 id 는 표마다 1 부터 세는 번호라, 새 DB 에서는 id 만으로 찾으면 서로 덮는다."""
    return {(e["event"], e["id"]): e for e in events}


async def _all(c, u: User, since: datetime, limit: int, **params) -> tuple[list[dict], list[bool]]:
    """쪽을 끝까지 — (사건 줄, 쪽마다 truncated)."""
    out, flags, cursor = [], [], None
    for _ in range(200):
        d = await _page(c, u, since, limit=limit, **({"cursor": cursor} if cursor else {}), **params)
        out += d["events"]
        flags.append(d["truncated"])
        if not d["truncated"]:
            return out, flags
        assert d["next_cursor"] and d["next_cursor"] != cursor, d
        cursor = d["next_cursor"]
    raise AssertionError("쪽이 끝나지 않는다")


async def test_events_come_in_time_name_id_order_and_every_page_size_gives_each_once(db):
    """같은 시각(t2)에 파일 둘 · 잡 · 리포트가 겹친다 — 어느 쪽 크기로 넘겨도 한 번씩 · 차례대로 · 마지막 쪽만 truncated 가 거짓이다."""
    a = await make_user(db, _dept())
    rows = _Rows()
    t0 = _window()
    t1, t2, t3, t4, t5 = (t0 + timedelta(seconds=s) for s in (1, 2, 3, 4, 5))
    try:
        sid = await rows.session(a, t1)
        f1, f2 = await rows.file(sid, t2), await rows.file(sid, t2)
        await rows.file(sid, t2, kind="output")                      # 산출 파일은 올린 것이 아니다
        j1 = await rows.job(sid, a, t2)
        j2 = await rows.job(sid, a, t3, status="failed")
        await rows.job(sid, a, None, status="running")               # 안 끝난 잡은 사건이 없다
        rep = await rows.report(sid, a, t2)
        run = await rows.campaign_run(a, t4, rep)
        await rows.campaign_run(a, t4, None)                         # 리포트를 잃은 런은 받은 사건이 없다
        auto = await rows.auto_run(a, t5)
        rr = await rows.recipe_run(a, sid, t5)
        want = sorted([
            (t1, svc.SESSION_CREATED, sid), (t2, svc.FILE_UPLOADED, f1), (t2, svc.FILE_UPLOADED, f2), (t2, svc.JOB_FINISHED, j1),
            (t2, svc.REPORT_INGESTED, rep), (t3, svc.JOB_FINISHED, j2), (t4, svc.CAMPAIGN_RUN_INGESTED, run),
            (t5, svc.AUTO_RUN_FINISHED, auto), (t5, svc.RECIPE_RUN_FINISHED, rr),
        ], key=lambda x: (x[0], x[1].encode(), x[2].encode()))
        async with client() as c:
            for limit in (1, 2, 3, 4, len(want) - 1, len(want), 500):
                got, flags = await _all(c, a, t0, limit)
                assert [(datetime.fromisoformat(e["at"]), e["event"], e["id"]) for e in got] == want, limit
                assert flags[-1] is False and all(flags[:-1]), (limit, flags)
                assert len(flags) == max(1, -(-len(want) // limit)), (limit, flags)   # 빈 쪽으로 끝나지 않는다
            # 첫 쪽만 — truncated 는 더 있을 때만 참이다
            assert (await _page(c, a, t0, limit=len(want)))["truncated"] is False
            assert (await _page(c, a, t0, limit=len(want) - 1))["truncated"] is True
            # 줄의 칸 — session_id 와 싸게 얻는 요약
            by = _by_event((await _page(c, a, t0, limit=50))["events"])
            job, camp, done = by[svc.JOB_FINISHED, j2], by[svc.CAMPAIGN_RUN_INGESTED, run], by[svc.AUTO_RUN_FINISHED, auto]
            recipe, up = by[svc.RECIPE_RUN_FINISHED, rr], by[svc.FILE_UPLOADED, f1]
            assert job["session_id"] == sid and job["status"] == "failed" and job["operation"] == "info"
            assert camp["campaign_id"] and camp["run_key"] == "k1" and camp["report_id"] == rep and camp["session_id"] == sid
            assert done["state"] == "done" and done["session_id"] is None
            assert recipe["status"] == "succeeded" and recipe["version"] == 1 and recipe["recipe"].startswith("chg_")
            assert up["filename"].endswith(".k") and up["size_bytes"] == 7 and by[svc.REPORT_INGESTED, rep]["kind"] == "sphere"
            # since 는 그 시각을 넣는다 · 그 앞은 뺀다
            assert [e["id"] for e in (await _page(c, a, t4))["events"]] == [w[2] for w in want if w[0] >= t4]
    finally:
        await rows.clear(a)


async def test_the_kinds_filter_and_unknown_names(db):
    a = await make_user(db, _dept())
    rows = _Rows()
    t0 = _window()
    try:
        sid = await rows.session(a, t0 + timedelta(seconds=1))
        fid = await rows.file(sid, t0 + timedelta(seconds=2))
        jid = await rows.job(sid, a, t0 + timedelta(seconds=3))
        await rows.report(sid, a, t0 + timedelta(seconds=4))
        async with client() as c:
            d = await _page(c, a, t0, kinds=f" {svc.JOB_FINISHED} ,{svc.FILE_UPLOADED},{svc.JOB_FINISHED}")
            assert [(e["event"], e["id"]) for e in d["events"]] == [(svc.FILE_UPLOADED, fid), (svc.JOB_FINISHED, jid)], d
            # 커서는 거른 쪽에서도 같은 차례 위의 자리다 — 거르기를 바꿔 이어 받아도 된다
            d = await _page(c, a, t0, kinds=svc.FILE_UPLOADED, limit=1)
            rest = await _page(c, a, t0, cursor=d["next_cursor"])
            assert [e["event"] for e in rest["events"]] == [svc.JOB_FINISHED, svc.REPORT_INGESTED], rest
            for bad in ("job.finished", "dynaforge.job.started", f"{svc.JOB_FINISHED},nope"):
                r = await c.get(API, params={"since": t0.isoformat(), "kinds": bad}, headers=auth(a))
                assert r.status_code == 400 and "모르는 사건 이름" in r.json()["message"], (bad, r.text)
    finally:
        await rows.clear(a)


async def test_each_event_follows_the_read_rule_of_its_target(db, monkeypatch):
    """같은 그룹은 공개 세션의 세션 · 파일 · 잡 · 리포트를 보고, 다른 그룹은 아무것도 못 본다. 세션을 닫으면 바로 안 보인다.
    캠페인 런 · 자동 실행 · 레시피 실행은 주인 것(레시피 실행은 시스템 관리자도). 게이트웨이 서비스 계정은 모든 사건을 머리 칸만으로 본다
    (사용자 결정 「서비스 계정은 전부, 머리만」 — 요약 칸이 없다)."""
    g = _dept()
    owner, mate, other = await make_user(db, g), await make_user(db, g), await make_user(db, _dept())
    admin, service = await make_user(db, _dept()), await make_user(db, _dept())
    rows = _Rows()
    t0 = _window()
    at = [t0 + timedelta(seconds=s) for s in range(1, 12)]
    try:
        async with SessionLocal() as s:
            await s.execute(update(User).where(User.id == admin.id).values(is_system_admin=True))
            await s.commit()
        monkeypatch.setattr(settings, "auto_service_emails", service.email)
        sid = await rows.session(owner, at[0], visibility="department")
        fid = await rows.file(sid, at[1])
        jid = await rows.job(sid, owner, at[2])
        rep = await rows.report(sid, owner, at[3])
        run = await rows.campaign_run(owner, at[4], rep)
        auto = await rows.auto_run(owner, at[5])
        rr = await rows.recipe_run(owner, sid, at[6])
        # 남의 닫힌 세션 안이라도 잡을 낸 사람은 그 잡을 본다(잡 읽기 관문과 같다)
        closed = await rows.session(owner, at[7])
        mates_job = await rows.job(closed, mate, at[8])
        shared = {sid, fid, jid, rep}
        async with client() as c:
            async def ids(u: User) -> set:
                return {e["id"] for e in (await _all(c, u, t0, 500))[0]}

            assert await ids(owner) == shared | {run, auto, rr, closed, mates_job}
            assert await ids(mate) == shared | {mates_job}, "같은 그룹은 세션 · 파일 · 잡 · 리포트만(캠페인 · 자동 · 레시피는 주인 것)"
            assert await ids(other) == set(), "다른 그룹이 사건을 봤다"
            assert await ids(admin) == {rr}, "시스템 관리자는 레시피 실행만 모두 본다(세션 · 리포트는 공개 범위 그대로)"
            everything = shared | {run, auto, rr, closed, mates_job}

            async def service_heads() -> list[dict]:
                """서비스 계정은 모두를 본다 — 공유 시험 DB 에 남은 먼 앞날의 남의 행은 이 시험의 창(분 단위) 밖이다."""
                return [e for e in (await _all(c, service, t0, 500))[0] if datetime.fromisoformat(e["at"]) < t0 + timedelta(minutes=1)]
            heads = await service_heads()
            assert {e["id"] for e in heads} == everything, "게이트웨이 서비스 계정은 모든 사건을 본다"
            assert all(set(e) == {"event", "at", "id", "session_id"} for e in heads), [e for e in heads if len(e) != 4]
            assert {e["event"] for e in heads} == set(svc.EVENTS)
            by_owner = _by_event((await _all(c, owner, t0, 500))[0])
            assert by_owner[svc.SESSION_CREATED, sid]["name"] and by_owner[svc.FILE_UPLOADED, fid]["filename"] and \
                by_owner[svc.RECIPE_RUN_FINISHED, rr]["recipe"], "주인은 요약 칸을 그대로 받는다"
            # 세션을 닫으면 같은 그룹에서 바로 사라진다 — 주인은 그대로
            async with SessionLocal() as s:
                await s.execute(update(Session).where(Session.id == sid).values(visibility="private"))
                await s.commit()
            assert await ids(mate) == {mates_job}
            assert await ids(owner) == shared | {run, auto, rr, closed, mates_job}
            assert {e["id"] for e in await service_heads()} == everything, "서비스 계정은 닫힌 세션의 사건도 머리 칸으로 본다"
    finally:
        await rows.clear(owner, mate, other, admin, service)


async def test_the_submitter_of_an_auto_run_sees_the_job_and_report_events_of_its_run_session(db, monkeypatch):
    """사용자 결정 12-03 「낸 사람에게 그 리포트 읽기」 — 자동 실행을 낸 사람은 제출 계정의 비공개 실행 세션에 든 잡 · 리포트의 사건을 본다
    (잡 · 리포트 읽기와 같은 술어). 세션 · 파일 사건은 그대로 안 보이고(실행 세션은 비공개), 같은 그룹은 아무것도 못 본다. 서비스 계정은
    예전처럼 모두를 머리 칸으로 본다."""
    g = _dept()
    owner, me, mate, service = await make_user(db, g), await make_user(db, g), await make_user(db, g), await make_user(db, _dept())
    rows = _Rows()
    t0 = _window()
    at = [t0 + timedelta(seconds=s) for s in range(1, 6)]
    try:
        monkeypatch.setattr(settings, "auto_service_emails", service.email)
        sid = await rows.session(owner, at[0])                  # 실행 세션 — 제출 계정 소유 · 비공개
        fid = await rows.file(sid, at[1])
        jid = await rows.job(sid, owner, at[2])
        rep = await rows.report(sid, owner, at[3])
        ref = await rows.auto_run(me, at[4], run_session_id=sid)
        async with client() as c:
            async def ids(u: User) -> set:
                return {e["id"] for e in (await _all(c, u, t0, 500))[0] if datetime.fromisoformat(e["at"]) < t0 + timedelta(minutes=1)}

            assert await ids(me) == {jid, rep, ref}, "낸 사람이 제 실행의 잡 · 리포트 사건을 못 봤거나 실행 세션이 열렸다"
            assert await ids(mate) == set(), "같은 그룹이 남의 실행 사건을 봤다"
            assert await ids(owner) == {sid, fid, jid, rep}
            assert await ids(service) == {sid, fid, jid, rep, ref}, "서비스 계정은 예전처럼 모두를 본다"
    finally:
        await rows.clear(owner, me, mate, service)


def _b64(obj) -> str:
    raw = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


async def test_a_bad_cursor_is_400_and_an_empty_page_keeps_the_cursor(db):
    a = await make_user(db, _dept())
    rows = _Rows()
    t0 = _window()
    try:
        sid = await rows.session(a, t0 + timedelta(seconds=1))
        async with client() as c:
            good = await _page(c, a, t0)
            assert [e["id"] for e in good["events"]] == [sid] and good["truncated"] is False
            cur = good["next_cursor"]
            # 끝까지 읽은 뒤 — 사건이 없으면 받은 커서를 그대로 돌려준다(다음 호출도 그 자리에서)
            again = await _page(c, a, t0, cursor=cur)
            assert again["events"] == [] and again["next_cursor"] == cur and again["truncated"] is False
            # 커서도 since 도 없는데 사건이 없으면 null
            assert (await _page(c, a, t0 + timedelta(days=1)))["next_cursor"] is None
            iso = (t0 + timedelta(seconds=1)).isoformat()
            for bad in ("not base64 !!", _b64(b"\xff\xfe"), _b64([1, 2]), _b64({"t": iso, "e": svc.SESSION_CREATED}),
                        _b64({"t": "어제", "e": svc.SESSION_CREATED, "i": "x"}),
                        _b64({"t": "2090-01-01T00:00:00", "e": svc.SESSION_CREATED, "i": "x"}),
                        _b64({"t": iso, "e": "dynaforge.nope", "i": "x"}), _b64({"t": iso, "e": svc.SESSION_CREATED, "i": ""})):
                r = await c.get(API, params={"cursor": bad}, headers=auth(a))
                assert r.status_code == 400 and "커서" in r.json()["message"], (bad, r.text)
            # 쪽 크기 경계 · 시각 꼴은 422
            for params in ({"limit": 0}, {"limit": svc.LIMIT_MAX + 1}, {"since": "어제"}):
                assert (await c.get(API, params=params, headers=auth(a))).status_code == 422, params
            # 시간대 없는 since 는 UTC 로 읽는다
            naive = (t0 + timedelta(seconds=1)).replace(tzinfo=None).isoformat()
            r = await c.get(API, params={"since": naive}, headers=auth(a))
            assert r.status_code == 200 and [e["id"] for e in r.json()["data"]["events"]] == [sid], r.text
    finally:
        await rows.clear(a)
