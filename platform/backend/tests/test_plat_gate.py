# stcx 제출 권한 관문 — 스위치가 켜지면 게이트웨이가 서명한 plat:smarttwin 이 없는 요청의 stcx 잡을 막고 막은 기록을 남긴다(12-03 D6)
"""포털 요청 followups-1017 §2 · 사용자 결정 12-03 D6 「지어 두고 스위치 끔」. 공유 시험 DB 라 이 시험이 만든 행만 치운다 — 관문을 지난
잡은 곧바로 canceled 로 돌려 떠 있는 워커가 집지 않게 한다."""
from __future__ import annotations

import hashlib
import hmac
import sys
import time
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from sqlalchemy import select, update

from app.config import settings
from app.models import Job, Session, SessionFile
from app.shared import storage
from tests.group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
SECRET = "plat-gate-secret"
ARGS = {"model": "model.k", "num_directions": 26, "job_name": "gate"}


def _plats(email: str, items: list[str]) -> dict:
    exp = int(time.time()) + 60
    joined = ",".join(sorted(items))
    sig = hmac.new(SECRET.encode(), f"v1|{email.lower()}|{joined}|{exp}".encode(), hashlib.sha256).hexdigest()
    return {"x-heax-user-plat": joined, "x-heax-plat-proof": f"v1.{exp}.{sig}"}


async def _session(db, u) -> str:
    sid = uuid.uuid4().hex[:26]
    s = Session(id=sid, user_id=u.id, name="gate", storage_path=storage.session_rel_dir(u.id, sid))
    db.add(s)
    await db.flush()
    rel = f"{s.storage_path}/model.k"
    storage.abs_path(rel).parent.mkdir(parents=True, exist_ok=True)
    storage.abs_path(rel).write_bytes(b"*KEYWORD\n*END\n")
    db.add(SessionFile(session_id=sid, filename="model.k", rel_path=rel, kind="input", size_bytes=14))
    await db.commit()
    return sid


async def _post(c, u, sid, op=None, args=None, **extra):
    r = await c.post(f"/api/v1/sessions/{sid}/jobs", headers=auth(u, **extra),
                     json={"operation": op or "stcx_fullangle_drop", "args": args or ARGS})
    if r.status_code in (200, 201):     # 관문을 지난 잡 — 워커가 집지 않게 곧바로 접는다
        from app.database import SessionLocal
        async with SessionLocal() as d:
            await d.execute(update(Job).where(Job.id == r.json()["data"]["id"]).values(status="canceled"))
            await d.commit()
    return r


async def test_the_gate_blocks_without_smarttwin_and_records_it(db, monkeypatch):
    monkeypatch.setattr(settings, "heax_gateway_secret", SECRET)
    u = await make_user(db)
    email = u.email
    try:
        sid = await _session(db, u)
        async with client() as c:
            assert (await _post(c, u, sid)).status_code != 403, "스위치가 꺼져 있는데 막았다"
            monkeypatch.setattr(settings, "stcx_require_plat", True)
            r = await _post(c, u, sid)
            assert r.status_code == 403 and r.json()["data"]["error"] == "plat_required" and "SmartTwin" in r.text, r.text
            row = (await db.execute(select(Job).where(Job.id == r.json()["data"]["job_id"]))).scalar_one()
            assert row.status == "failed" and "권한 없음" in row.error_summary and row.user_id == u.id, "막은 기록이 없다"
            r = await _post(c, u, sid, **_plats(email, ["plat:dynaforge"]))
            assert r.status_code == 403 and "plat:dynaforge" in r.text, "다른 권한만 있는데 지났다"
            r = await _post(c, u, sid, **_plats("someone@else.test", ["plat:smarttwin"]))
            assert r.status_code == 403, "남의 증명으로 지났다"
            r = await _post(c, u, sid, **_plats(email, ["plat:smarttwin", "plat:dynaforge"]))
            assert r.status_code != 403, r.text
            # 후처리 예약은 stcx 잡을 내지 않는다 — 관문 밖
            r = await _post(c, u, sid, op="postprocess", args={"job_key": "stcx:1", "sim_type": "fullangle_drop"})
            assert r.status_code != 403, r.text
    finally:
        await drop(u)
