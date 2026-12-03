# 바뀐 것 목록의 울타리 — 사건 시각은 그 행을 쓰는 트랜잭션 안에서 잰다(DB 시각) · 후처리 스캔이 잡마다 제 트랜잭션 시각을 적는다
"""계획 docs/01-plan/features/finish-all-1203.plan.md 갈래 α(B1) 검토 반영 — 늦게 커밋되는 사건이 빠지지 않게.

울타리(changes/services.py 머리글)는 「열린 트랜잭션이 아직 적지 않은 사건의 시각은 그 트랜잭션의 시작 시각 이상이다」 에 기댄다. 쓰는 쪽이
트랜잭션 밖에서 잰 시각(스캔 첫 시각 · 파이썬 시계)을 적으면 그 기댐이 깨진다 — 여기서 쓰는 자리를 못박는다.
"""
from __future__ import annotations

import asyncio
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid
from sqlalchemy import text

import app as app_pkg
from app.database import SessionLocal
from app.models import ImpactReport, Job, Session
from app.shared import storage
from app.worker import postprocess_return as pr
from group_helpers import drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")

# 사건 시각 칸 — 세션 · 파일 · 리포트의 created_at 은 서버 기본값(now())뿐이고, 끝난 시각 · 받은 시각은 DB 시각 식으로만 적는다
_WRITE = re.compile(r"\.(finished_at|ingested_at)\s*=[^=]|\b(finished_at|ingested_at)=|\.created_at\s*=[^=]|\bcreated_at=")
_DB_TIME = ("func.clock_timestamp()", "func.now()", "=now()")
_NOT_EVENTS = {"worker/plm_sync.py"}     # 기준정보 받기 기록(onto_sync_runs) — 사건 표가 아니다


async def test_event_time_columns_are_only_written_with_db_time():
    """앱 코드가 사건 시각 칸을 파이썬 시각으로 적는 자리가 없다 — 쓰는 트랜잭션보다 앞선 시각이 울타리를 빠져나간다."""
    root = Path(app_pkg.__file__).resolve().parent
    bad = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        if rel in _NOT_EVENTS:
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if "mapped_column" in line or not _WRITE.search(line):
                continue
            if not any(t in line for t in _DB_TIME):
                bad.append(f"{rel}:{i}: {line.strip()}")
    assert not bad, "사건 시각을 DB 시각이 아닌 값으로 적는다:\n" + "\n".join(bad)


async def test_a_postprocess_scan_stamps_each_job_inside_its_own_transaction(db, monkeypatch):
    """후처리 스캔은 잡마다 따로 커밋한다 — 스캔 첫 시각(now)을 끝난 시각으로 적으면 잡의 트랜잭션보다 앞선다. 끝난 시각은 그 잡을
    적는 트랜잭션이 시작한 뒤의 시각이어야 한다(두 잡 모두)."""
    u = await make_user(db, f"FENCE-{uuid.uuid4().hex[:8]}")
    sid = ulid.new().str
    keys = [f"stcx:{uuid.uuid4().int % 10**12}" for _ in range(2)]
    jids = [ulid.new().str for _ in keys]
    try:
        async with SessionLocal() as s:
            s.add(Session(id=sid, user_id=u.id, name="fence", storage_path=storage.session_rel_dir(u.id, sid)))
            await s.flush()
            for key, jid in zip(keys, jids):
                s.add(ImpactReport(id=ulid.new().str, session_id=sid, user_id=u.id, kind="sphere", label="fence",
                                   external_job_key=key))
                s.add(Job(id=jid, session_id=sid, user_id=u.id, operation="postprocess", args={}, status="running",
                          external_kind=pr.KIND, external_ref={"job_key": key}))
            await s.commit()
        starts: dict[str, datetime] = {}
        real = pr.poll_one

        async def watched(dbx, job, now):
            starts[job.id] = (await dbx.execute(text("SELECT now()"))).scalar_one()   # 이 잡을 적는 트랜잭션의 시작
            await asyncio.sleep(0.2)
            await real(dbx, job, now)
        monkeypatch.setattr(pr, "poll_one", watched)
        scan_now = datetime.now(timezone.utc)
        await asyncio.sleep(0.2)
        async with SessionLocal() as s:
            await pr._poll_jobs(s, jids, scan_now)
        async with SessionLocal() as s:
            got = {j.id: j for j in (await s.execute(Job.__table__.select().where(Job.id.in_(jids)))).all()}
        for jid in jids:
            assert got[jid].status == "succeeded", got[jid]
            assert got[jid].finished_at >= starts[jid] > scan_now, (jid, got[jid].finished_at, starts[jid], scan_now)
    finally:
        await drop(u)
