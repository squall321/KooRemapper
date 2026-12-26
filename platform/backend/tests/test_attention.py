# 「지금 볼 것」(GET /attention) — 무엇이 할 일로 남고 무엇이 끝난 일로 빠지는지, 차례 · 상한 · 남의 것 가리기를 시험한다
"""계획 docs/01-plan/features/console-insight-1226.plan.md. 작업은 queued 로 넣지 않는다 — 떠 있는 워커가 집어 간다."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid

from app.models import ImpactReport, Job, Session, SessionFile
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

NOW = datetime.now(timezone.utc)


def ago(**k):
    return NOW - timedelta(**k)


async def session(db, user, name, at=None, **more) -> str:
    sid = ulid.new().str
    db.add(Session(id=sid, user_id=user.id, name=name, storage_path=f"t/{sid}", created_at=at or ago(minutes=5), updated_at=at or ago(minutes=5), **more))
    await db.flush()
    return sid


async def job(db, user, sid, op, status, at, error=None) -> str:
    jid = ulid.new().str
    db.add(Job(id=jid, session_id=sid, user_id=user.id, operation=op, args={}, status=status, created_at=at, finished_at=None if status == "running" else at, error_summary=error))
    await db.flush()
    return jid


async def look(c, user, q="") -> dict:
    got = await c.get(f"/api/v1/attention{q}", headers=auth(user))
    assert got.status_code == 200, got.text
    return got.json()["data"]


async def test_a_failure_stays_until_the_same_operation_succeeds(db):
    me, other = await make_user(db), await make_user(db)
    try:
        sid, theirs = await session(db, me, "내 덱"), await session(db, other, "남의 덱", visibility="company")
        left = await job(db, me, sid, "map", "failed", ago(hours=2), "[STEP] reading\n[ERROR] 파트 7 이 없습니다\nexit 1")
        await job(db, me, sid, "contact", "failed", ago(hours=3), "[ERROR] 곧 고쳐질 실패")
        await job(db, me, sid, "contact", "succeeded", ago(hours=1))
        await job(db, me, sid, "info", "failed", ago(days=9), "[ERROR] 오래된 실패")
        await job(db, me, sid, "strip", "canceled", ago(hours=1))
        await job(db, other, theirs, "map", "failed", ago(hours=1), "[ERROR] 남의 실패")
        live = await job(db, me, sid, "explicit", "running", ago(minutes=1))
        await db.commit()
        async with client() as c:
            d = await look(c, me)
            assert [(i["kind"], i["level"], i["ref"], i["href"], i["detail"]) for i in d["items"]] == [("job_failed", "error", left, f"/jobs/{left}", "파트 7 이 없습니다")]
            assert d["items"][0]["title"].startswith("map ") and d["items"][0]["session_name"] == "내 덱"
            assert [(r["id"], r["operation"], r["status"]) for r in d["running"]] == [(live, "explicit", "running")]
            assert d["total"] == 1 and d["sessions"] == {"mine": 1, "looked": 1} and d["capped"] is False
    finally:
        await drop(me, other)


async def test_a_returned_deck_is_done_once_it_was_used(db):
    me = await make_user(db)
    try:
        src = await session(db, me, "원본")
        back = lambda item: {"kind": "app", "session_id": src, "app": "MagneticsForge", "item": item, "revision": "r2", "actor": "person"}
        fresh = await session(db, me, "돌아온 코일", ago(hours=1), derived_from=back("무선충전 코일"))
        ran = await session(db, me, "이미 돌린 것", ago(hours=2), derived_from=back("다른 코일"))
        await job(db, me, ran, "info", "succeeded", ago(hours=1))
        onward = await session(db, me, "이어서 고친 것", ago(hours=2), derived_from=back("셋째"))
        await session(db, me, "그 다음 판", ago(hours=1), derived_from={"kind": "carryover", "session_id": onward})
        await session(db, me, "오래된 것", ago(days=20), derived_from=back("넷째"))
        await db.commit()
        async with client() as c:
            d = await look(c, me)
            got = [(i["session_id"], i["href"]) for i in d["items"] if i["kind"] == "deck_returned"]
            assert got == [(fresh, f"/sessions/{fresh}?tab=compare")], d["items"]
            assert "MagneticsForge · 무선충전 코일 · r2" in d["items"][0]["title"]
    finally:
        await drop(me)


async def test_order_errors_first_then_risky_reports_and_the_limit(db):
    me = await make_user(db)
    try:
        sid = await session(db, me, "낙하")
        broken = await session(db, me, "덜 올린 덱", ago(hours=6))
        db.add(SessionFile(session_id=broken, filename="main.k", rel_path=f"t/{broken}/main.k", kind="input", size_bytes=1,
                           meta={"nodes": 8, "elements": 1, "parts": 1, "includes": ["mesh.k"], "modelmeta": {"parts": [{"pid": 1, "title": "a", "elem_class": "solid", "n_elems": 1}]}}))
        crit = lambda n: [{"title": f"f{i}", "severity": "CRITICAL"} for i in range(n)] + [{"title": "x", "severity": "INFO"}]
        ids = []
        for i in range(5):
            ids.append(ulid.new().str)
            db.add(ImpactReport(id=ids[-1], session_id=sid, user_id=me.id, kind="sphere", label=f"낙하 {i}", max_severity="CRITICAL", findings=crit(i + 1), created_at=ago(hours=10 - i),
                                parts=[{"part_id": 3, "name": "PCB\\PCB"}], summary={"worst_stress": {"value": 10.0, "part_id": 3}}))
        db.add(ImpactReport(id=ulid.new().str, session_id=sid, user_id=me.id, kind="sphere", label="조용한 것", max_severity="INFO", created_at=ago(hours=1)))
        db.add(ImpactReport(id=ulid.new().str, session_id=sid, user_id=me.id, kind="sphere", label="오래된 것", max_severity="CRITICAL", created_at=ago(days=30)))
        await db.commit()
        async with client() as c:
            d = await look(c, me)
            assert [i["kind"] for i in d["items"]] == ["deck_error", "report_critical", "report_critical", "report_critical"], d["items"]
            assert "mesh.k" in d["items"][0]["detail"] or "파일 1개" in d["items"][0]["detail"], d["items"][0]
            assert [i["ref"] for i in d["items"][1:]] == ids[:1:-1] and "5건" in d["items"][1]["title"] and "PCB · PCB" in d["items"][1]["detail"]
            cut = await look(c, me, "?limit=2")
            assert len(cut["items"]) == 2 and cut["total"] == 4
            assert (await c.get("/api/v1/attention?limit=0", headers=auth(me))).status_code == 422
            assert (await c.get("/api/v1/attention")).status_code == 401
    finally:
        await drop(me)
