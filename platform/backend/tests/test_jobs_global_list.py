# 전체 작업 목록(GET /jobs — 12-03 콘솔 UX U1) — 내가 낸 잡만 세션을 건너 최신순 · 쪽 넘김 total · 상태/오퍼레이션 거르기 · 세션 이름
"""계획 docs/01-plan/features/console-ux-1203.plan.md U1. 남이 낸 잡(공유받은 세션의 잡)은 이 목록에 없다 — 세션 화면에서 본다."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid

from app.database import SessionLocal
from app.models import Job
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _session(c, u, name) -> str:
    r = await c.post("/api/v1/sessions", json={"name": name}, headers=auth(u))
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


async def test_my_jobs_across_sessions_newest_first_with_paging_and_filters(db):
    a, b = await make_user(db, "JG1"), await make_user(db, "JG1")
    try:
        async with client() as c:
            s1, s2 = await _session(c, a, "잡 목록 하나"), await _session(c, a, "잡 목록 둘")
            sb = await _session(c, b, "남의 세션")             # 같은 그룹 — a 에게 보이지만 b 의 잡은 a 의 목록에 없다
            t0 = datetime.now(timezone.utc) - timedelta(hours=1)
            plan = [(s1, "info", "succeeded"), (s1, "map", "failed"), (s2, "info", "running"), (s2, "bend", "queued"),
                    (s1, "info", "canceled")]
            ids = []
            async with SessionLocal() as d:
                for i, (sid, op, st) in enumerate(plan):
                    jid = ulid.new().str
                    ids.append(jid)
                    d.add(Job(id=jid, session_id=sid, user_id=a.id, operation=op, args={"n": i}, status=st,
                              created_at=t0 + timedelta(minutes=i)))
                d.add(Job(id=ulid.new().str, session_id=sb, user_id=b.id, operation="info", args={}, status="succeeded"))
                await d.commit()

            r = await c.get("/api/v1/jobs", headers=auth(a))
            assert r.status_code == 200, r.text
            page = r.json()["data"]
            assert page["total"] == 5 and page["truncated"] is False
            assert [j["id"] for j in page["items"]] == ids[::-1], "최신순"
            names = {j["id"]: j["session_name"] for j in page["items"]}
            assert names[ids[0]] == "잡 목록 하나" and names[ids[2]] == "잡 목록 둘"
            assert page["items"][0]["args"] == {"n": 4} and "external" in page["items"][0]

            r = await c.get("/api/v1/jobs", params={"limit": 2, "offset": 2}, headers=auth(a))
            page = r.json()["data"]
            assert [j["id"] for j in page["items"]] == [ids[2], ids[1]] and page["total"] == 5 and page["truncated"] is True

            r = await c.get("/api/v1/jobs", params={"status": "active"}, headers=auth(a))
            assert sorted(j["status"] for j in r.json()["data"]["items"]) == ["queued", "running"]
            assert r.json()["data"]["total"] == 2
            r = await c.get("/api/v1/jobs", params={"operation": "info"}, headers=auth(a))
            assert [j["id"] for j in r.json()["data"]["items"]] == [ids[4], ids[2], ids[0]]
            r = await c.get("/api/v1/jobs", params={"operation": "info", "status": "succeeded"}, headers=auth(a))
            assert [j["id"] for j in r.json()["data"]["items"]] == [ids[0]]

            # 남의 목록에는 남의 잡만 · 모르는 상태는 422 · 토큰 없으면 401
            r = await c.get("/api/v1/jobs", headers=auth(b))
            assert r.json()["data"]["total"] == 1 and r.json()["data"]["items"][0]["session_name"] == "남의 세션"
            assert (await c.get("/api/v1/jobs", params={"status": "done"}, headers=auth(a))).status_code == 422
            assert (await c.get("/api/v1/jobs")).status_code == 401
            # /jobs/{id} 는 그대로다(목록 라우트가 가로채지 않는다)
            assert (await c.get(f"/api/v1/jobs/{ids[0]}", headers=auth(a))).json()["data"]["id"] == ids[0]
    finally:
        await drop(a, b)
