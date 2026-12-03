# 같은 그룹 보기(사용자 결정 12-02) — 공유받은 세션의 작업 결과와 리포트를 같은 그룹이 읽는다. 쓰기(취소 · 고치기 · 지우기)는 주인만
"""계획 docs/01-plan/features/group-view-1202.plan.md §2 A.

읽기 판정은 세션 공개 범위 그대로다(shared/visibility.py) — 작업은 잡이 든 세션이, 리포트는 리포트가 든 세션이 보이면 연다. 찾기 · facet 은
상세와 같은 술어를 쓴다(찾을 수 있는 것과 열 수 있는 것이 어긋나면 비교가 안 된다). 공개 범위를 닫으면 바로 안 보인다.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import ulid

from app.database import SessionLocal
from app.models import Job, Session
from app.shared import storage
from group_helpers import auth, client, drop, make_user

pytestmark = pytest.mark.asyncio(loop_scope="session")
_SPHERE = Path("/data/SmartTwinPostprocessor/lib/koo_sphere_report/examples/Test_001_report.html")


async def _group_session(c, owner) -> dict:
    r = await c.post("/api/v1/sessions", json={"name": "그룹 세션"}, headers=auth(owner))
    assert r.status_code in (200, 201), r.text
    s = r.json()["data"]
    assert s["visibility"] == "department"
    return s


async def test_jobs_of_a_group_session_are_read_by_the_group_and_only_the_owner_cancels(db):
    a, b, other = await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            s = await _group_session(c, b)
            up = await c.post(f"/api/v1/sessions/{s['id']}/files", files=[("files", ("in.k", b"*KEYWORD\n*NODE\n*END\n"))],
                              headers=auth(b))
            fid = up.json()["data"][0]["id"]
            out = storage.ensure_session_dir(b.id, s["id"]) / "job.stdout"
            out.write_text("손님에게 보일 기록 100%\n", encoding="utf-8")
            jid = ulid.new().str
            async with SessionLocal() as db2:
                db2.add(Job(id=jid, session_id=s["id"], user_id=b.id, operation="info", args={}, status="succeeded",
                            stdout_path=str(out), output_file_ids=[fid]))
                await db2.commit()

            rows = await c.get(f"/api/v1/sessions/{s['id']}/jobs", headers=auth(a))
            assert rows.status_code == 200 and [j["id"] for j in rows.json()["data"]["items"]] == [jid], rows.text
            assert (await c.get(f"/api/v1/jobs/{jid}", headers=auth(a))).status_code == 200
            assert "손님에게 보일 기록" in (await c.get(f"/api/v1/jobs/{jid}/logs", headers=auth(a))).text
            outs = await c.get(f"/api/v1/jobs/{jid}/outputs", headers=auth(a))
            assert [f["id"] for f in outs.json()["data"]] == [fid], outs.text
            assert (await c.get(f"/api/v1/jobs/{jid}/diagnostics", headers=auth(a))).status_code == 200
            # 쓰기는 주인만 — 취소는 읽을 수 있어도 404(무엇이 있는지 말하지 않는다)
            assert (await c.post(f"/api/v1/jobs/{jid}/cancel", headers=auth(a))).status_code == 404
            assert (await c.post(f"/api/v1/sessions/{s['id']}/jobs", json={"operation": "info", "args": {}},
                                 headers=auth(a))).status_code == 404
            # 다른 그룹 · 닫은 뒤
            for path in (f"/api/v1/sessions/{s['id']}/jobs", f"/api/v1/jobs/{jid}", f"/api/v1/jobs/{jid}/outputs"):
                assert (await c.get(path, headers=auth(other))).status_code == 404, path
            assert (await c.patch(f"/api/v1/sessions/{s['id']}", json={"visibility": "private"}, headers=auth(b))).status_code == 200
            for path in (f"/api/v1/sessions/{s['id']}/jobs", f"/api/v1/jobs/{jid}", f"/api/v1/jobs/{jid}/logs"):
                assert (await c.get(path, headers=auth(a))).status_code == 404, path
            assert (await c.get(f"/api/v1/jobs/{jid}", headers=auth(b))).status_code == 200   # 주인은 그대로
    finally:
        await drop(a, b, other)


@pytest.mark.skipif(not _SPHERE.exists(), reason="전각도 낙하 리포트 표본이 없다")
async def test_reports_of_a_group_session_are_read_and_found_by_the_group_and_only_the_owner_changes_them(db):
    from app.modules.reports import services as rsvc
    a, b, other = await make_user(db, "G1"), await make_user(db, "G1"), await make_user(db, "G2")
    try:
        async with client() as c:
            s = await _group_session(c, b)
            async with SessionLocal() as db2:
                rep = await rsvc.ingest_report(db2, await db2.get(Session, s["id"]), filename="Test_001_report.html",
                                               raw=_SPHERE.read_bytes())
                rid = rep.id
            assert (await c.get(f"/api/v1/sessions/{s['id']}/reports", headers=auth(a))).json()["data"][0]["id"] == rid
            for path in (f"/api/v1/reports/{rid}", f"/api/v1/reports/{rid}/cases", f"/api/v1/reports/{rid}/directional"):
                r = await c.get(path, headers=auth(a))
                assert r.status_code == 200, (path, r.text[:200])
            found = await c.get("/api/v1/reports", params={"session_id": s["id"]}, headers=auth(a))
            assert [x["id"] for x in found.json()["data"]] == [rid], found.text[:300]
            facets_a = (await c.get("/api/v1/reports/facets", headers=auth(a))).json()["data"]
            facets_o = (await c.get("/api/v1/reports/facets", headers=auth(other))).json()["data"]
            assert facets_a != facets_o, "찾기 facet 이 상세와 다른 술어를 쓴다 — 같은 그룹 리포트가 세어지지 않았다"
            # 쓰기는 주인만
            assert (await c.patch(f"/api/v1/reports/{rid}", json={"variation": "남이 고침"}, headers=auth(a))).status_code == 404
            assert (await c.delete(f"/api/v1/reports/{rid}", headers=auth(a))).status_code == 404
            # 다른 그룹은 못 열고 못 찾는다
            assert (await c.get(f"/api/v1/reports/{rid}", headers=auth(other))).status_code == 404
            assert (await c.get(f"/api/v1/sessions/{s['id']}/reports", headers=auth(other))).status_code == 404
            assert (await c.get("/api/v1/reports", params={"session_id": s["id"]}, headers=auth(other))).json()["data"] == []
            # 닫으면 같은 그룹도 바로
            await c.patch(f"/api/v1/sessions/{s['id']}", json={"visibility": "private"}, headers=auth(b))
            assert (await c.get(f"/api/v1/reports/{rid}", headers=auth(a))).status_code == 404
            assert (await c.get("/api/v1/reports", params={"session_id": s["id"]}, headers=auth(a))).json()["data"] == []
            assert (await c.get(f"/api/v1/reports/{rid}", headers=auth(b))).status_code == 200
    finally:
        await drop(a, b, other)
